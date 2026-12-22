"""The Novig bot inside the NBA recorder, at the T-15 lock. Dry run unless every live switch is on.

nba/scripts/lock_v2_plays.py calls start() the moment a lock poll has written the Plays ledger, before that ledger is published,
so the bot prices each play seconds after it locks instead of waiting for the published file. It runs on a thread next to the
publish and finish() waits for it, with a cap, so it can never hold the lock up for long or stop the recorder.

Dry by default: it reads Novig's public production books (keyless) so the would-buy prices are real; the paper exchange has empty books.

Live (real orders on https://api.novig.com) needs ALL of these, and any one missing means a dry pass. The Connect Novig modal sets all of them in one
step (Live trading: scripts/novig_bot/arm.py, through the owner's signed-in gh), and its Turn off live / Disconnect sets NOVIG_LIVE=0 again:
    NOVIG_LIVE=1                  repository variable vars.NOVIG_LIVE (the owner's switch; it stands in for live_allowed in novig-bot/config.json here)
    NOVIG_KEY_ID, NOVIG_KEY_PEM   repository secrets: the trading key's id and its private key (PEM text, written to a 0600 temp file per pass)
    NOVIG_ALLOW_PRODUCTION=1      repository variable vars.NOVIG_ALLOW_PRODUCTION (real money)
and then the engine's own gates: Novig's location check must pass, the outcome must have no fills on Novig the ledger does not know about,
the caps and the 3u daily loss stop. NOVIG_BOT_KILL=1 (vars.NOVIG_BOT_KILL) stops new orders at once. Live orders go to their own ledger,
novig/bot_live_ledger.json, committed with the poll like the dry one.

Each would-buy row in the ledger also carries:
    poll_t     when this poll read its prices (the lock's own clock)
    quote_t    when the bot finished pricing that play against Novig's book
    quote_s    quote_t - poll_t: how long after the lock poll a live order would have gone out
"""
import os
import shutil
import tempfile
import threading
import time

from scripts.polymarket_bot.http import get_json

from . import settings as S, engine, ledger as L

HOST = 'https://api.novig.com'
LEDGER = os.path.join('novig', 'bot_dry_ledger.json')     # under the recorder's nba-data root; the recorder already commits novig/
LIVE_LEDGER = os.path.join('novig', 'bot_live_ledger.json')
JOIN_S = 90
SKIP_LOG_MAX = 400                                        # plays kept in skip_log, newest by last_t
GEO_WARN_H = 24                                           # warn when Novig's location pass expires within this many hours


class _Args:
    def __init__(self, plays, state, config, live=False):
        self.plays, self.state, self.config, self.live = plays, state, config, live


def live_wanted(environ=None):
    """The recorder-side switches: the owner's variable and both secrets. The engine still checks live_allowed and NOVIG_ALLOW_PRODUCTION."""
    e = os.environ if environ is None else environ
    return e.get('NOVIG_LIVE') == '1' and bool(e.get('NOVIG_KEY_ID')) and bool((e.get('NOVIG_KEY_PEM') or '').strip())


def live_config(config, tmp, unit_usd=None):
    """The repo config with live_allowed true: on the recorder NOVIG_LIVE=1 is the owner's switch (set from the Connect Novig modal). Every other
    setting (caps, loss stop, kill switch, triggers) comes from novig-bot/config.json unchanged."""
    import json
    cfg = {}
    if config and os.path.isfile(config):
        with open(config) as f:
            cfg = json.load(f)
    cfg['live_allowed'] = True
    if unit_usd:                                         # 1u from novig/settings.json: unit_usd = bankroll_usd x unit_pct, so set the bankroll
        cfg['bankroll_usd'] = round(unit_usd / float(cfg.get('unit_pct') or 0.01), 2)
    path = os.path.join(tmp, 'config_live.json')
    with open(path, 'w') as f:
        json.dump(cfg, f)
    return path


def _key_file(pem, tmp):
    path = os.path.join(tmp, 'novig_key.pem')
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as f:
        f.write(pem.strip() + '\n')
    return path


def geo_note(geo, now):
    """None, or a warning line about Novig's location pass (lapsed, or expiring within GEO_WARN_H)."""
    if not geo:
        return None
    if geo.get('code'):
        return 'Novig location check is failing (%s): no live orders until the Novig app is opened in a permitted state' % geo['code']
    exp = geo.get('expiresAt')
    if not exp:
        return 'Novig has no location pass on file: open the Novig app in a permitted state'
    try:
        from datetime import datetime
        t = datetime.fromisoformat(exp.replace('Z', '+00:00')).timestamp()
    except ValueError:
        return None
    if t - now < GEO_WARN_H * 3600:
        return 'Novig location pass expires in %.1f h: open the Novig app in a permitted state to renew it' % max(0, (t - now) / 3600)
    return None


def keep_skips(led, poll_t):
    """last_skips holds only the latest pass. Keep every play's skip reasons across passes in skip_log, so a night's misses can be explained
    afterwards (on Dec 20 2026, 10 of 12 locked plays were skipped and only the last pass's reasons survived)."""
    log = led.setdefault('skip_log', {})
    for s in led.get('last_skips') or []:
        pid = s.get('play_id')
        why = s.get('why') or ''
        if not pid or why == 'already handled':
            continue
        e = log.setdefault(pid, {'first_t': int(poll_t), 'name': s.get('name'), 'mkt': s.get('mkt'), 'line': s.get('line'),
                                 'side': s.get('side'), 'start': s.get('start'), 'whys': []})
        e['last_t'] = int(poll_t)
        if s.get('best_ask') is not None:
            e['best_ask'] = s['best_ask']
        if why not in e['whys']:
            e['whys'] = (e['whys'] + [why])[-6:]
    if len(log) > SKIP_LOG_MAX:
        for pid in sorted(log, key=lambda k: log[k].get('last_t', 0))[:len(log) - SKIP_LOG_MAX]:
            del log[pid]


def run(plays_path, poll_t, state_path, config=None, fetch=get_json, official_fn=None, now=None, pace=0.1, live_env=None, http=None):
    """One pass over the Plays ledger at plays_path, dry unless live_env (the key and switches) is given. Returns a short status line.
    Raises only on a bug in the caller's paths."""
    before = {k: (r.get('t'), r.get('attempts')) for k, r in L.load(state_path)['rows'].items()}
    kw = {} if official_fn is None else {'official_fn': official_fn}
    if http is not None:
        kw['http'] = http
    t0 = now if now is not None else time.time()
    live = live_env is not None
    env = dict(live_env or {}, NOVIG_HOST=HOST)
    rc = engine.run(_Args(plays_path, state_path, config if config and os.path.isfile(config) else None, live=live), fetch=fetch, now=t0,
                    env=env, pace=pace, **kw)
    if live and rc != 0:
        return 'novig live refused (see the line above): no orders this pass'
    led = L.load(state_path)
    keep_skips(led, poll_t)
    # every row this pass wrote: a new play, or a refused order tried again (the engine rewrites that row, so its stamp from the first try is gone)
    new = [k for k, r in led['rows'].items() if before.get(k) != (r.get('t'), r.get('attempts'))]
    for k in new:
        r = led['rows'][k]
        qt = r.get('quote_t') or t0
        r.update(poll_t=int(poll_t), quote_s=round(qt - poll_t, 1), at='lock')
    L.save(state_path, led)
    if live:
        note = geo_note(led.get('geo'), t0)
        if note:
            print('::warning title=Novig location::' + note, flush=True)
        return 'novig LIVE: %d orders, %d skips%s' % (len(new), len(led.get('last_skips') or []), ' | ' + note if note else '')
    return 'novig dry: %d would-buy, %d skips' % (len(new), len(led.get('last_skips') or []))


def start(plays_path, poll_t, data_root, workspace):
    """Copy the ledger (the caller deletes its temp dir) and price it on a thread. Returns the thread, or None."""
    if not data_root or not os.path.isfile(plays_path):
        return None
    tmp = tempfile.mkdtemp(prefix='novig-dry-')          # outside nba-data, so a slow run never leaves the copy in a commit
    snap = os.path.join(tmp, 'v2_plays.json')
    shutil.copy(plays_path, snap)
    config = os.path.join(workspace, 'novig-bot', 'config.json')
    box = {}
    live = live_wanted()

    def work():
        nonlocal live
        try:
            note = ''
            if live:                                     # the owner's on/off and 1u, read fresh each pass (scripts/novig_bot/settings.py)
                st = S.read_remote(data_root)
                if st is None or not st['live']:
                    live = False
                    note = ' (live off: %s)' % ('settings unreadable' if st is None else 'turned off')
            if live:
                e = os.environ
                config_live = live_config(config, tmp, S.unit_of(st, S.read_firestore()))   # 1u: newest of the file and the page's save
                lenv = {'NOVIG_KEY_ID': e['NOVIG_KEY_ID'], 'NOVIG_KEY_PATH': _key_file(e['NOVIG_KEY_PEM'], tmp),
                        'NOVIG_ALLOW_PRODUCTION': e.get('NOVIG_ALLOW_PRODUCTION', ''), 'NOVIG_BOT_KILL': e.get('NOVIG_BOT_KILL', '')}
                box['out'] = run(snap, poll_t, os.path.join(data_root, LIVE_LEDGER), config_live, live_env=lenv)
            else:
                box['out'] = run(snap, poll_t, os.path.join(data_root, LEDGER), config) + note
        except BaseException as e:                       # the bot must never take the lock down
            box['out'] = 'novig %s skipped %s %s' % ('live' if live else 'dry', type(e).__name__, str(e)[:200])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    th = threading.Thread(target=work, name='novig-live' if live else 'novig-dry', daemon=True)
    th.box = box
    th.start()
    return th


def finish(th, timeout=JOIN_S):
    """Wait for the thread, at most `timeout` seconds, and print what it did. A slow run keeps going in the background."""
    if th is None:
        return None
    th.join(timeout)
    out = th.box.get('out') if not th.is_alive() else 'novig still running after %ds' % timeout
    print(out, flush=True)
    return out
