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
the caps and the 3u nightly loss stop. To stop a running recorder, turn live off (novig/settings.json, read before every pass and again before every
order); NOVIG_BOT_KILL=1 is read once, when a recorder run starts, so it only stops the next run. Live orders go to their own ledger,
novig/bot_live_ledger.json, committed with the poll like the dry one.

Each would-buy row in the ledger also carries:
    poll_t     when this poll read its prices (the lock's own clock)
    quote_t    when the bot finished pricing that play against Novig's book
    quote_s    quote_t - poll_t: how long after the lock poll a live order would have gone out
"""
import json
import os
import shutil
import tempfile
import threading
import time

from scripts.polymarket_bot.http import get_json

from . import settings as S, engine, ledger as L, pool as P

HOST = 'https://api.novig.com'
LEDGER = os.path.join('novig', 'bot_dry_ledger.json')     # under the recorder's nba-data root; the recorder already commits novig/
LIVE_LEDGER = os.path.join('novig', 'bot_live_ledger.json')
JOIN_S = 90
SKIP_LOG_MAX = 400                                        # plays kept in skip_log, newest by last_t
GEO_WARN_H = 24                                           # warn when Novig's location pass expires within this many hours


class _Args:
    def __init__(self, plays, state, config, live=False, pool=None, more=None):
        self.plays, self.state, self.config, self.live, self.pool, self.more = plays, state, config, live, pool, more


def live_wanted(environ=None):
    """The recorder-side switches: the owner's variable and both secrets. The engine still checks live_allowed and NOVIG_ALLOW_PRODUCTION."""
    e = os.environ if environ is None else environ
    return e.get('NOVIG_LIVE') == '1' and bool(e.get('NOVIG_KEY_ID')) and bool((e.get('NOVIG_KEY_PEM') or '').strip())


def equity_unit(cfg, data_root):
    """Base 1u in dollars from live wallet equity (total_equity_usd x equity_unit_pct, floor $1), or None when unavailable."""
    pct = (cfg or {}).get('equity_unit_pct')
    if not data_root or not isinstance(pct, (int, float)) or isinstance(pct, bool) or not (0 < pct <= 0.10):
        return None
    import json
    for rel in (WALLET_FILE, LIVE_LEDGER):
        p = os.path.join(data_root, rel)
        if not os.path.isfile(p):
            continue
        try:
            with open(p) as f:
                d = json.load(f)
            eq = d.get('total_equity_usd') if rel == WALLET_FILE else (d.get('wallet') or {}).get('total_equity_usd')
            if isinstance(eq, (int, float)) and eq > 0:
                return round(max(1.0, float(eq) * float(pct)), 2)
        except (OSError, ValueError):
            pass
    return None


def live_config(config, tmp, unit_usd=None, data_root=None):
    """The repo config with live_allowed true: on the recorder NOVIG_LIVE=1 is the owner's switch (set from the Connect Novig modal). Every other
    setting (caps, loss stop, kill switch, triggers) comes from novig-bot/config.json unchanged."""
    import json
    cfg = {}
    if config and os.path.isfile(config):
        with open(config) as f:
            cfg = json.load(f)
    cfg['live_allowed'] = True
    u = equity_unit(cfg, data_root) or unit_usd
    if u:                                                # 1u from live equity compounding (when configured) else novig/settings.json
        cfg['bankroll_usd'] = round(u / float(cfg.get('unit_pct') or 0.01), 2)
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
    if not geo or geo.get('unread'):                     # a trading key cannot read it; a lapsed pass then shows as a 451 on an order (led['blocked'])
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
        if why.startswith('outside the time window'):    # the minute count made every pass a new reason and pushed the real one out
            if s.get('start') and poll_t >= s['start']:
                continue
            why = 'outside the time window'
        if not pid or why == 'already handled':
            continue
        e = log.setdefault(pid, {'first_t': int(poll_t), 'name': s.get('name'), 'mkt': s.get('mkt'), 'line': s.get('line'),
                                 'side': s.get('side'), 'start': s.get('start'), 'whys': []})
        e['last_t'] = int(poll_t)
        for k in ('best_ask', 'net', 'rule', 'p_ceiling', 'fair_buffer'):
            if s.get(k) is not None:
                e[k] = s[k]
        if why not in e['whys']:
            e['whys'] = (e['whys'] + [why])[-6:]
    if len(log) > SKIP_LOG_MAX:
        for pid in sorted(log, key=lambda k: log[k].get('last_t', 0))[:len(log) - SKIP_LOG_MAX]:
            del log[pid]


def run(plays_path, poll_t, state_path, config=None, fetch=get_json, official_fn=None, now=None, pace=0.0, live_env=None, http=None, live_check=None, pool=None):
    """One pass over the Plays ledger at plays_path, dry unless live_env (the key and switches) is given. Returns a short status line.
    pool: the frozen qualifiers (pool.freeze) to pick from by best price; None = the page's Plays list.
    Raises only on a bug in the caller's paths."""
    before = {k: (r.get('t'), r.get('attempts')) for k, r in L.load(state_path)['rows'].items()}
    kw = {} if official_fn is None else {'official_fn': official_fn}
    if http is not None:
        kw['http'] = http
    t0 = now if now is not None else time.time()
    live = live_env is not None
    env = dict(live_env or {}, NOVIG_HOST=HOST)
    rc = engine.run(_Args(plays_path, state_path, config if config and os.path.isfile(config) else None, live=live, pool=pool,
                          more=others(plays_path)), fetch=fetch, now=t0,
                    env=env, pace=pace, live_check=live_check, **kw)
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
        b = led.get('blocked')
        if b:
            print('::error title=Novig blocked the bot::%s. No more calls to Novig from this run. Fix the cause, then turn live off and on.' % b['code'], flush=True)
        note = geo_note(led.get('geo'), t0)
        if note:
            print('::warning title=Novig location::' + note, flush=True)
        return 'novig LIVE: %d orders, %d skips%s' % (len(new), len(led.get('last_skips') or []), ' | ' + note if note else '')
    return 'novig dry: %d would-buy, %d skips' % (len(new), len(led.get('last_skips') or []))


def others(plays_path):
    """Reads the watch and passed ledgers beside plays_path, when asked: that is where a bet the page's cap cut gets its result."""
    def read():
        import json
        out = []
        for f in ('v2_passed.json', 'v2_watch.json'):
            try:
                with open(os.path.join(os.path.dirname(plays_path), f)) as fh:
                    out.append(json.load(fh))
            except (OSError, ValueError):
                pass
        return out
    return read


def settle_live(plays_path, state_path):
    """Results for live bets already placed, on passes where live is off (a live pass settles its own). No Novig call."""
    if not os.path.isfile(state_path):
        return
    import json
    with open(plays_path) as f:
        doc = json.load(f)
    led = L.load(state_path)
    if L.settle(led, doc, 'live', others(plays_path)):
        L.save(state_path, led)


PICK_S = 60


def picked(rows, state):
    """The frozen qualifiers the pick pass chose (its ledger holds one row per pick), each with that row."""
    led = L.load(state)['rows']
    return [(p, led[k]) for p in rows for k in [L.key('dry', p['prop'], p['start'])] if k in led]


def first_order_open(data_root, now):
    """True while a pick pass may take one play past the price limit (engine.FIRST_ORDER_NIGHTS): no live bet has filled, or may have filled, tonight, and
    no pick is waiting on a game that has not tipped."""
    night = engine.night_of(now)
    if night not in engine.FIRST_ORDER_NIGHTS:
        return False
    live = L.load(os.path.join(data_root, LIVE_LEDGER))['rows'].values()
    dry = L.load(os.path.join(data_root, LEDGER))['rows'].values()
    return not any((r.get('filled') or r.get('unconfirmed')) and engine.night_of(r['start']) == night for r in live) and not any(r['start'] > now for r in dry)


def _american(p):
    return -round(100 * p / (1 - p)) if p >= .5 else round(100 * (1 - p) / p)


def pick(plays_path, poll_t, data_root, workspace, out_path, run_fn=None, timeout=PICK_S):
    """Choose this poll's Plays: price the frozen qualifiers on Novig's public books and keep the best, by pool.py's caps. The picks live in the dry ledger, so a
    slot stays taken across polls. Writes the picks as ledger rows priced at Novig's ask plus fee, and returns out_path. The live bot then buys from these.
    The bot's loss stop and kill switch do not apply here: they stop bets, not the record of the rule."""
    import json
    state = os.path.join(data_root, LEDGER)
    rows = freeze_pool(os.path.join(os.path.dirname(plays_path), 'novig_pool.json'), data_root, poll_t)
    if rows:
        tmp = tempfile.mkdtemp(prefix='novig-pick-')
        cfg = {}
        src = os.path.join(workspace, 'novig-bot', 'config.json')
        if os.path.isfile(src):
            with open(src) as f:
                cfg = json.load(f)
        u = equity_unit(cfg, data_root)
        if not u:
            st_path = os.path.join(data_root, 'novig', 'settings.json')
            if os.path.isfile(st_path):
                try:
                    with open(st_path) as f:
                        st = S.valid(json.load(f))
                    if st and st.get('unit_usd'):
                        u = st['unit_usd']
                except (OSError, ValueError):
                    pass
        if u:
            cfg['bankroll_usd'] = round(u / float(cfg.get('unit_pct') or 0.01), 2)
        cfg.update(kill_switch=False, pick='best_price', first_order=first_order_open(data_root, poll_t), caps_units=dict(cfg.get('caps_units') or {}, daily_loss_stop=1e6, open=1e6))
        path = os.path.join(tmp, 'config.json')
        with open(path, 'w') as f:
            json.dump(cfg, f)
        box = {}

        def work():
            try:
                box['out'] = (run_fn or run)(plays_path, poll_t, state, path, pool=rows)
            except BaseException as e:
                box['out'] = 'novig picks failed %s %s' % (type(e).__name__, str(e)[:200])
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
                _running.release()
        if _running.acquire(blocking=False):             # never beside a bot pass: both write novig/
            th = threading.Thread(target=work, name='novig-pick', daemon=True)
            th.start()
            th.join(timeout)
            print('picks:', box.get('out', 'still pricing after %ds' % timeout), flush=True)
        else:
            shutil.rmtree(tmp, ignore_errors=True)
            print('picks: a bot pass is still running, no new picks this poll', flush=True)
    out = []
    for p, r in picked(rows, state):
        cost = round(r['avg_px'] + r['avg_fee'], 4)
        row = json.loads(json.dumps(p))
        px_doc = {'am': _american(cost), 'p': cost, 'book': 'Novig', 'ask': r['avg_px'], 'fee': r['avg_fee'], 'kal': False}
        if r.get('tif') == 'PO':
            px_doc['tif'] = 'PO'
        row['first'].update(us=row['first'].get('price'), price=px_doc)
        out.append(row)
    with open(out_path, 'w') as f:
        json.dump(out, f)
    return out_path


def freeze_pool(path, data_root, poll_t):
    """This poll's qualifiers, frozen per game. A missing or broken list means no new games: the bot buys nothing from them, never the other rule's picks."""
    import json
    try:
        with open(path) as f:
            doc = json.load(f)
    except (OSError, ValueError):
        print('::warning title=Novig bot::no qualifier list from the lock this poll: no new games are priced', flush=True)
        doc = None
    return P.freeze(os.path.join(data_root, P.FILE), doc, poll_t)


_running = threading.Lock()


def _live_env_for(e, key_path, settings_t=0):
    return {'NOVIG_HOST': HOST, 'NOVIG_KEY_ID': e['NOVIG_KEY_ID'], 'NOVIG_KEY_PATH': key_path,
            'NOVIG_ALLOW_PRODUCTION': e.get('NOVIG_ALLOW_PRODUCTION', ''), 'NOVIG_BOT_KILL': e.get('NOVIG_BOT_KILL', ''),
            'NOVIG_RUN_ID': e.get('GITHUB_RUN_ID', ''), 'NOVIG_SETTINGS_T': str(settings_t)}


def _adverse_resting_reasons(unconf, cfg, now, fetch=None):
    """Check free public Novig book on open resting PO orders; flag any whose market midpoint dropped below our resting bid by > adverse_drop_tol."""
    from . import markets as M
    tol = float((cfg.get('maker') or {}).get('adverse_drop_tol', 0.005))
    getter = fetch or get_json
    reasons = {}
    for r in unconf:
        if r.get('tif') != 'PO' or not r.get('order_id') or not r.get('market_id') or not r.get('outcome_id'):
            continue
        our_bid = float(r.get('limit') or r.get('price') or 0)
        if our_bid <= 0 or (r.get('start') or 0) <= now:
            continue
        try:
            bk = getter('%s%s/markets/%s/book' % (HOST, engine.PUBLIC, r['market_id']))
            orders = (bk or {}).get('orders') or {}
            buy_id = r['outcome_id']
            other_ids = [oid for oid in orders.keys() if oid != buy_id]
            asks = M.ask_levels(bk, other_ids[0]) if other_ids else []
            bids = [float(o['price']) for o in (orders.get(buy_id) or []) if o.get('price') is not None]
            best_ask = float(asks[0][0]) if asks else None
            best_bid = max(bids) if bids else None
            mid = (best_ask + best_bid) / 2.0 if (best_ask is not None and best_bid is not None) else best_ask
            if mid is not None and (mid < our_bid - tol - 1e-9 or (best_ask is not None and best_ask < our_bid - 1e-9)):
                reasons[r['order_id']] = 'adverse_price(mid=%.3f<bid=%.3f)' % (mid, our_bid)
        except Exception:
            continue
    return reasons


def _maintain_resting_locked(data_root, config, now, e, st, tmp, http=None, delete=None, sleep=time.sleep, book_fetch=None):
    """Cancel resting PO orders (when live is off, inside cancel_before_start_s, or adverse market move) and reconcile unconfirmed live rows.
    Caller must hold _running and own tmp. Returns (canceled, confirmed) or None when nothing needed a signed call."""
    live_state = os.path.join(data_root, LIVE_LEDGER)
    if not os.path.isfile(live_state):
        return None
    led = L.load(live_state)
    unconf = [r for r in led['rows'].values() if r.get('mode') == 'live' and r.get('unconfirmed')]
    if not unconf:
        return None
    from . import config as C
    cfg = C.load(config if config and os.path.isfile(config) else None, e)
    cancel_s = int((cfg.get('maker') or {}).get('cancel_before_start_s', 120))
    live_off = bool(cfg.get('kill_switch')) or (st is not None and not st['live'])
    adverse = _adverse_resting_reasons(unconf, cfg, now, fetch=book_fetch) if not live_off else {}
    need_cancel = [r for r in unconf if r.get('tif') == 'PO' and r.get('order_id')
                   and (live_off or now >= (r.get('start') or 0) - cancel_s or r['order_id'] in adverse)]
    need_rec = [r for r in unconf if r.get('order_id')
                or (not r.get('order_id') and now - (r.get('t') or now) >= engine.UNKNOWN_WAIT_S)]
    if not need_cancel and not need_rec:
        return None
    lenv = _live_env_for(e, _key_file(e['NOVIG_KEY_PEM'], tmp), (st or {}).get('t', 0))
    if engine.still_blocked(led.get('blocked'), lenv, now):
        return None
    if e.get('NOVIG_ALLOW_PRODUCTION') != '1':
        return None
    from .account import Reader
    from . import exec_live
    reader = Reader(lenv, http)
    cl = exec_live.client(lenv)
    nr = 0
    if not live_off and not reader.blocked:
        nr = engine.reconcile(led, reader, sleep=sleep, now=now)
    still_cancel = [r for r in led['rows'].values() if r.get('mode') == 'live' and r.get('unconfirmed') and r.get('tif') == 'PO' and r.get('order_id')
                    and (live_off or now >= (r.get('start') or 0) - cancel_s or r['order_id'] in adverse)]
    nc = engine.cancel_resting(led, cl, HOST, reader, cfg, now, halted=live_off, delete=delete, sleep=sleep, state_path=live_state, force_reasons=adverse) if still_cancel and not reader.blocked else 0
    if live_off and not reader.blocked:
        nr += engine.reconcile(led, reader, sleep=sleep, now=now)
    if reader.blocked and not led.get('blocked'):
        led['blocked'] = {'code': reader.blocked, 'at': int(now), 'run': lenv.get('NOVIG_RUN_ID')}
    if nc or nr or reader.blocked:
        L.save(live_state, led)
    return nc, nr


def start(plays_path, poll_t, data_root, workspace):
    """Copy the ledger (the caller deletes its temp dir) and price it on a thread. Returns the thread, or None."""
    if not data_root or not os.path.isfile(plays_path):
        return None
    if not _running.acquire(blocking=False):             # two passes at once would overwrite each other's ledger rows
        print('novig: the last pass is still running, skipping this one', flush=True)
        return None
    try:
        tmp = tempfile.mkdtemp(prefix='novig-dry-')      # outside nba-data, so a slow run never leaves the copy in a commit
        snap = os.path.join(tmp, 'v2_plays.json')
        shutil.copy(plays_path, snap)
        for f in ('v2_passed.json', 'v2_watch.json'):
            src = os.path.join(os.path.dirname(plays_path), f)
            if os.path.isfile(src):
                shutil.copy(src, os.path.join(tmp, f))
    except BaseException:
        _running.release()
        raise
    config = os.path.join(workspace, 'novig-bot', 'config.json')
    box = {}
    live = live_wanted()

    def still_on():
        st = S.read_remote(data_root)                    # an unreadable file here is a git hiccup: the pass started from a good read, so go on
        return st is None or st['live']

    def work():
        nonlocal live
        try:
            note = ''
            # the bot buys the NBA Plays the lock just picked plus any enabled multi-sport plays (NFL props, CBB/NBA game lines) from v2_plays.json
            pool = [dict(p, first_order=True) if r.get('ceiling_src') == engine.FIRST_ORDER else p for p, r in picked(P.freeze(os.path.join(data_root, P.FILE), None, poll_t), os.path.join(data_root, LEDGER))]
            try:
                from . import config as C
                with open(snap) as _sf:
                    _sdoc = json.load(_sf)
                pool += P.extra_plays(_sdoc, C.load(config if os.path.isfile(config) else None, os.environ), poll_t)
            except Exception:
                pass
            st = None
            if live:                                     # the owner's on/off and 1u, read fresh each pass (scripts/novig_bot/settings.py)
                st = S.read_remote(data_root)
                if st is None or not st['live']:
                    live = False
                    note = ' (live off: %s)' % ('settings unreadable' if st is None else 'turned off')
                    if st is not None and not st['live']:
                        res = _maintain_resting_locked(data_root, config, time.time(), os.environ, st, tmp)
                        if res and (res[0] or res[1]):
                            note += ' [canceled %d resting, confirmed %d]' % res
            if live:
                e = os.environ
                config_live = live_config(config, tmp, S.unit_of(st, S.read_firestore()), data_root=data_root)   # 1u: live equity compounding, else newest saved 1u
                lenv = {'NOVIG_KEY_ID': e['NOVIG_KEY_ID'], 'NOVIG_KEY_PATH': _key_file(e['NOVIG_KEY_PEM'], tmp),
                        'NOVIG_ALLOW_PRODUCTION': e.get('NOVIG_ALLOW_PRODUCTION', ''), 'NOVIG_BOT_KILL': e.get('NOVIG_BOT_KILL', ''),
                        'NOVIG_RUN_ID': e.get('GITHUB_RUN_ID', ''), 'NOVIG_SETTINGS_T': str(st['t'])}
                box['out'] = run(snap, poll_t, os.path.join(data_root, LIVE_LEDGER), config_live, live_env=lenv, live_check=still_on, pool=pool)
            else:
                settle_live(snap, os.path.join(data_root, LIVE_LEDGER))
                box['out'] = run(snap, poll_t, os.path.join(data_root, LEDGER), config, pool=pool) + note
        except BaseException as e:                       # the bot must never take the lock down
            box['out'] = 'novig %s skipped %s %s' % ('live' if live else 'dry', type(e).__name__, str(e)[:200])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            _running.release()

    th = threading.Thread(target=work, name='novig-live' if live else 'novig-dry', daemon=True)
    th.box = box
    th.start()
    return th


def maintain_live(data_root, config=None, now=None, environ=None, http=None, delete=None, sleep=time.sleep, book_fetch=None):
    """Between locks (including after the last game tips or when live is turned off): cancel resting PO orders past T-2m, halted, or on adverse price moves,
    and reconcile unconfirmed live rows so last-wave fills don't stay stuck until the next evening. Zero Novig calls when nothing is unconfirmed."""
    e = os.environ if environ is None else environ
    now = time.time() if now is None else now
    if not data_root or not (e.get('NOVIG_KEY_ID') and (e.get('NOVIG_KEY_PEM') or '').strip()):
        return None
    live_state = os.path.join(data_root, LIVE_LEDGER)
    if not os.path.isfile(live_state):
        return None
    led = L.load(live_state)
    if not any(r.get('mode') == 'live' and r.get('unconfirmed') for r in led['rows'].values()):
        return None
    if not _running.acquire(blocking=False):
        return None
    tmp = None
    try:
        st = S.read_remote(data_root)
        tmp = tempfile.mkdtemp(prefix='novig-maint-')
        res = _maintain_resting_locked(data_root, config, now, e, st, tmp, http=http, delete=delete, sleep=sleep, book_fetch=book_fetch)
        if not res or (res[0] == 0 and res[1] == 0):
            return None
        return 'novig maintain: canceled %d resting, confirmed %d' % res
    except BaseException as x:
        return 'novig maintain skipped %s' % type(x).__name__
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        _running.release()


PASSED_URL = engine.PLAYS_URL.replace('v2_plays.json', 'v2_passed.json')
_ETAG_CACHE = {}


def _etag_get(url):
    """Fetch JSON with If-None-Match ETag caching: 304 Not Modified returns cached doc in ~50ms with zero download."""
    import urllib.error
    import urllib.request
    ent = _ETAG_CACHE.get(url)
    hdrs = {'User-Agent': 'Vault-NovigBot/1.0', 'Cache-Control': 'no-cache', 'Pragma': 'no-cache'}
    if ent and ent.get('etag'):
        hdrs['If-None-Match'] = ent['etag']
    req = urllib.request.Request(url, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            doc = json.loads(r.read().decode('utf-8'))
            _ETAG_CACHE[url] = {'etag': r.headers.get('ETag'), 'doc': doc}
            return doc
    except urllib.error.HTTPError as e:
        if e.code == 304 and ent:
            return ent['doc']
        raise


def _enrich_open_rows(led, *docs):
    """Backfill away/home (book) and gid/espnId/team (prop) on open live rows missing them so Plays shows matchups and live-tracks."""
    plays = {}
    for d in docs:
        if isinstance(d, dict):
            plays.update(d.get('plays') or {})
    if not plays:
        return 0
    changed = 0
    for r in (led.get('rows') or {}).values():
        if r.get('mode') != 'live' or not (r.get('filled') or 0) or r.get('failed') or r.get('settled'):
            continue
        p = plays.get(r.get('play_id'))
        if not isinstance(p, dict):
            continue
        if r.get('kind') == 'book' and (not r.get('away') or not r.get('home')):
            gm = p.get('game') or {}
            if gm.get('away') and not r.get('away'):
                r['away'] = gm['away']; changed += 1
            if gm.get('home') and not r.get('home'):
                r['home'] = gm['home']; changed += 1
        elif r.get('kind') != 'book' and (not r.get('gid') or r.get('espnId') is None or not r.get('team')):
            pr = p.get('prop') or {}
            if pr.get('gid') and not r.get('gid'):
                r['gid'] = pr['gid']; changed += 1
            if pr.get('espnId') is not None and r.get('espnId') is None:
                r['espnId'] = pr['espnId']; changed += 1
            if pr.get('team') and not r.get('team'):
                r['team'] = pr['team']; changed += 1
    return changed


_ESPN_SB = {
    'nba': ('basketball/nba', ''),
    'nfl': ('football/nfl', ''),
    'cbb': ('basketball/mens-college-basketball', '&groups=50&limit=500'),
    'cfb': ('football/college-football', '&groups=80&limit=200'),
}
_NBA_PARTS = {
    'pts': ('points',), 'reb': ('rebounds',), 'ast': ('assists',),
    '3pm': ('threePointFieldGoalsMade',), 'stl': ('steals',), 'blk': ('blocks',),
    'pra': ('points', 'rebounds', 'assists'), 'pa': ('points', 'assists'),
    'ra': ('rebounds', 'assists'), 'pr': ('points', 'rebounds'), 'sb': ('steals', 'blocks'),
}


def _norm_tm(s):
    import re
    s = re.sub(r'\b(jr|sr|ii|iii|iv|v)\b\.?', '', str(s or '').lower())
    s = re.sub(r'[^a-z0-9]+', ' ', s)
    return re.sub(r'\bst\b', 'state', s).strip()


def _match_espn_team(comp, tok):
    if not comp or not tok:
        return False
    tm = comp.get('team') or {}
    ab = ''.join(ch for ch in str(tm.get('abbreviation') or '').upper() if ch.isalnum())
    tk_ab = ''.join(ch for ch in str(tok).upper() if ch.isalnum())
    if ab and tk_ab and ab == tk_ab:
        return True
    n = _norm_tm(tok)
    if len(n) < 4:
        return False
    for f in ('location', 'shortDisplayName', 'displayName'):
        y = _norm_tm(tm.get(f))
        if y and (y == n or y.startswith(n + ' ') or n.startswith(y + ' ')):
            return True
    return False


def _espn_ymd(ts):
    import datetime as dt
    from zoneinfo import ZoneInfo
    return dt.datetime.fromtimestamp(ts, ZoneInfo('America/New_York')).strftime('%Y%m%d')


def _apply_grade(r, st, now):
    c, fee, px = r['filled'], r.get('avg_fee') or 0.0, r['avg_px']
    pnl = (c * (1 - px) - c * fee) / 100 if st == 'won' else (-c * px - c * fee) / 100 if st == 'lost' else 0.0
    r.update(settled=True, result=st, pnl_usd=round(pnl, 4), settled_at=int(now), settle_src='espn_fast')
    if st == 'void':
        r['pnl_unknown'] = True


def _espn_get(url):
    import urllib.request
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode('utf-8'))


def _fast_settle_espn(led, now, fetch=None):
    """Settle finished live bets directly from ESPN (within 60s of Final) so Plays doesn't wait 30-60m for Update Sharp Money."""
    due = [r for r in (led.get('rows') or {}).values()
           if r.get('mode') == 'live' and (r.get('filled') or 0) > 0 and not r.get('failed')
           and not r.get('unconfirmed') and not r.get('settled')
           and r.get('start') and now - r['start'] >= 5400]
    if not due:
        return 0
    getter = fetch or _espn_get
    sb_cache, nba_cache = {}, {}
    n = 0
    for r in due:
        sp = r.get('sport') or 'nba'
        if r.get('kind') == 'book' and sp in _ESPN_SB and (r.get('away') or r.get('home')):
            ymd = _espn_ymd(r['start'])
            key = (sp, ymd)
            if key not in sb_cache:
                path, q = _ESPN_SB[sp]
                try:
                    sb_cache[key] = getter('https://site.api.espn.com/apis/site/v2/sports/%s/scoreboard?dates=%s%s' % (path, ymd, q)) or {}
                except Exception:
                    sb_cache[key] = {}
            ev = None
            for cand in (sb_cache[key].get('events') or []):
                cs = ((cand.get('competitions') or [{}])[0].get('competitors') or [])
                away_c = next((c for c in cs if c.get('homeAway') == 'away'), None)
                home_c = next((c for c in cs if c.get('homeAway') == 'home'), None)
                if r.get('away') and r.get('home'):
                    if _match_espn_team(away_c, r['away']) and _match_espn_team(home_c, r['home']):
                        ev = cand; break
                elif (r.get('away') and _match_espn_team(away_c, r['away'])) or (r.get('home') and _match_espn_team(home_c, r['home'])):
                    ev = cand; break
            if not ev:
                continue
            comp = (ev.get('competitions') or [{}])[0]
            st_t = ((comp.get('status') or {}).get('type') or {})
            if st_t.get('state') != 'post' or not st_t.get('completed'):
                continue
            cs = comp.get('competitors') or []
            try:
                away_s = int(next(c for c in cs if c.get('homeAway') == 'away')['score'])
                home_s = int(next(c for c in cs if c.get('homeAway') == 'home')['score'])
            except Exception:
                continue
            mkt, side, line = r.get('mkt'), r.get('side'), r.get('line')
            res = None
            if mkt == 'tot' and line is not None:
                tot = away_s + home_s
                res = 'void' if tot == line else ('won' if (tot > line) == (side == 'over') else 'lost')
            elif mkt == 'sp' and line is not None:
                my_s, opp_s = (home_s, away_s) if side == 'home' else (away_s, home_s)
                my_line = line if side == 'home' else -line
                m = round(my_s - opp_s + my_line, 4)
                res = 'void' if m == 0 else ('won' if m > 0 else 'lost')
            elif mkt == 'ml':
                diff = (home_s - away_s) if side == 'home' else (away_s - home_s)
                res = 'void' if diff == 0 else ('won' if diff > 0 else 'lost')
            if res:
                _apply_grade(r, res, now); n += 1
        elif r.get('kind') != 'book' and sp == 'nba' and r.get('gid') and r.get('espnId') is not None and r.get('mkt') in _NBA_PARTS:
            gid = str(r['gid'])
            if gid not in nba_cache:
                try:
                    nba_cache[gid] = getter('https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event=%s' % gid) or {}
                except Exception:
                    nba_cache[gid] = {}
            doc = nba_cache[gid]
            st_t = ((((doc.get('header') or {}).get('competitions') or [{}])[0].get('status') or {}).get('type') or {})
            if st_t.get('state') != 'post' or not st_t.get('completed'):
                continue
            ath, mins = {}, 0
            for t_blk in ((doc.get('boxscore') or {}).get('players') or []):
                for b in (t_blk.get('statistics') or []):
                    keys = b.get('keys') or []
                    for a in (b.get('athletes') or []):
                        aid = str((a.get('athlete') or {}).get('id') or '')
                        stats = a.get('stats') or []
                        if a.get('didNotPlay') or not stats:
                            ath[aid] = None; continue
                        vals = {}
                        for k_idx, k_name in enumerate(keys):
                            if k_idx < len(stats):
                                try:
                                    vals[k_name] = int(stats[k_idx])
                                except ValueError:
                                    pass
                        mins += vals.get('minutes', 0)
                        ath[aid] = vals
            if mins < 200:
                continue
            eid = str(r['espnId'])
            if eid not in ath or ath[eid] is None:
                _apply_grade(r, 'void', now); n += 1
                continue
            parts = _NBA_PARTS[r['mkt']]
            if any(p not in ath[eid] for p in parts):
                continue
            cur = sum(ath[eid][p] for p in parts)
            line, side = r.get('line'), r.get('side')
            if line is None:
                continue
            res = 'void' if cur == line else ('won' if (cur > line) == (side == 'over') else 'lost')
            _apply_grade(r, res, now); n += 1
    return n


def trade_extra(data_root, config=None, now=None, environ=None, fetch=None, espn_fetch=None):
    """Between NBA locks (and every 60s in fast_poll): trade open NBA Over Steam, CBB/CFB game lines, and NFL props from v2_plays.json + v2_passed.json.
    Uses ETag caching so unchanged polls take ~50ms and zero Novig API calls."""
    e = os.environ if environ is None else environ
    if not data_root or not live_wanted(e):
        return None
    if not _running.acquire(blocking=False):
        return None
    tmp = tempfile.mkdtemp(prefix='novig-extra-')
    try:
        t = time.time() if now is None else now
        from . import config as C
        cfg_path = config if config and os.path.isfile(config) else None
        cfg = C.load(cfg_path, e)
        if cfg.get('kill_switch') or not any((cfg.get('triggers') or {}).get(k, {}).get('enabled') for k in ('nba_steam', 'm6_high', 'nfl_prop', 'cbb_book', 'nba_book', 'cfb_book')):
            return None
        st = S.read_remote(data_root)
        if st is None or not st['live']:
            return None
        getter = fetch or _etag_get
        doc = getter(engine.PLAYS_URL)
        try:
            passed_doc = getter(PASSED_URL) if fetch is None else (fetch(PASSED_URL) if PASSED_URL else None)
        except Exception:
            passed_doc = None
        if passed_doc is doc:
            passed_doc = None
        live_state = os.path.join(data_root, LIVE_LEDGER)
        led = L.load(live_state) if os.path.isfile(live_state) else {'rows': {}}
        settled = 0
        enriched = 0
        if os.path.isfile(live_state):
            if any(r.get('mode') == 'live' and (r.get('filled') or 0) > 0 and not r.get('settled') and not r.get('failed') for r in led['rows'].values()):
                settled = L.settle(led, doc, 'live')
                if passed_doc:
                    settled += L.settle(led, passed_doc, 'live')
            enriched = _enrich_open_rows(led, doc, passed_doc)
            if fetch is None or espn_fetch is not None:
                settled += _fast_settle_espn(led, t, fetch=espn_fetch)
            if settled or enriched:
                L.save(live_state, led)
        extra = P.extra_plays(doc, cfg, t, passed_doc=passed_doc)
        if not extra:
            return (('novig settle: %d settled' % settled) if settled else ('novig meta: %d enriched' % enriched)) if (settled or enriched) else None
        todo = []
        for p in extra:
            mins = (p['start'] - t) / 60
            if mins < cfg['min_minutes_before_start'] or mins > cfg['max_hours_before_start'] * 60:
                continue
            _, _, _, _, _, _, key_obj = engine._row_meta(p)
            prev = led['rows'].get(L.key('live', key_obj, p['start']))
            if prev and (prev.get('unconfirmed') or prev.get('settled') or prev.get('filled') or prev.get('attempts', 0) >= cfg['max_attempts_per_play']):
                continue
            todo.append(p)
        if not todo:
            return (('novig settle: %d settled' % settled) if settled else ('novig meta: %d enriched' % enriched)) if (settled or enriched) else None
        snap = os.path.join(tmp, 'v2_plays.json')
        with open(snap, 'w') as f:
            json.dump(doc, f, separators=(',', ':'))
        if passed_doc:
            with open(os.path.join(tmp, 'v2_passed.json'), 'w') as f:
                json.dump(passed_doc, f, separators=(',', ':'))
        config_live = live_config(cfg_path, tmp, S.unit_of(st, S.read_firestore()), data_root=data_root)
        lenv = _live_env_for(e, _key_file(e['NOVIG_KEY_PEM'], tmp), st['t'])
        return run(snap, t, live_state, config_live, live_env=lenv, pool=todo)
    except BaseException as exc:
        return 'novig extra skipped %s %s' % (type(exc).__name__, str(exc)[:160])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        _running.release()


def capture_closes(data_root, now=None, fetch=None):
    """Capture free public Novig book midpoint inside T-15m before tip/kickoff for filled live bets, giving 100% CLV coverage."""
    if not data_root:
        return None
    live_state = os.path.join(data_root, LIVE_LEDGER)
    if not os.path.isfile(live_state):
        return None
    t = time.time() if now is None else now
    led = L.load(live_state)
    due = [r for r in led['rows'].values()
           if r.get('mode') == 'live' and (r.get('filled') or 0) > 0 and not r.get('failed')
           and r.get('market_id') and r.get('outcome_id') and r.get('start')
           and r['start'] - 900 <= t <= r['start'] + 120
           and t - (r.get('close_t') or 0) >= 60]
    if not due:
        return None
    if not _running.acquire(blocking=False):
        return None
    try:
        from . import markets as M
        led = L.load(live_state)
        getter = fetch or get_json
        hit = 0
        for r in led['rows'].values():
            if not (r.get('mode') == 'live' and (r.get('filled') or 0) > 0 and not r.get('failed')
                    and r.get('market_id') and r.get('outcome_id') and r.get('start')
                    and r['start'] - 900 <= t <= r['start'] + 120
                    and t - (r.get('close_t') or 0) >= 60):
                continue
            try:
                bk = getter('%s%s/markets/%s/book' % (HOST, engine.PUBLIC, r['market_id']))
                orders = (bk or {}).get('orders') or {}
                buy_id = r['outcome_id']
                other_ids = [oid for oid in orders.keys() if oid != buy_id]
                asks = M.ask_levels(bk, other_ids[0]) if other_ids else []
                bids = [float(o['price']) for o in (orders.get(buy_id) or []) if o.get('price') is not None]
                best_ask = float(asks[0][0]) if asks else None
                best_bid = max(bids) if bids else None
                mid = (best_ask + best_bid) / 2.0 if (best_ask is not None and best_bid is not None) else (best_ask if best_ask is not None else best_bid)
                if mid is not None and 0 < mid < 1:
                    r['close_px'] = round(mid, 4)
                    r['close_t'] = int(t)
                    r['close_src'] = 'novig_book'
                    hit += 1
            except Exception:
                continue
        if hit:
            L.save(live_state, led)
            return 'novig closes: captured %d' % hit
        return None
    finally:
        _running.release()


WALLET_FILE = os.path.join('novig', 'wallet.json')        # its own file: a balance read never touches the ledger the orders depend on
WALLET_S = 15 * 60
WALLET_JOIN_S = 20
HIST_MAX, HIST_GAP_S = 600, 3 * 3600
_reading = threading.Lock()


def _load_json(path):
    import json
    try:
        with open(path) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def read_wallet(path, env, now, http=None):
    """One signed read of the bot's own wallet into path: the latest numbers plus a short history for the Plays tab. A failed read keeps the last good
    numbers and their time, and says the read failed. Reads only: nothing here can place an order or move money."""
    import json
    from .account import Reader, snapshot
    from .safe_error import safe_error
    doc = _load_json(path)
    reader = Reader(env, http)
    doc['tried'] = int(now)
    doc.pop('blocked', None)
    try:
        w = snapshot(reader)
        w = {k: (round(v, 2) if isinstance(v, float) else v) for k, v in w.items() if k != 'fills_by_order'}
        doc.update(w, at=int(now))
        doc.pop('error', None)
        point = [int(now), w['total_equity_usd'], w['cash_usd'], w['open_exposure_usd']]
        hist = doc.get('hist') or []
        if not hist or hist[-1][1:] != point[1:] or now - hist[-1][0] >= HIST_GAP_S:
            hist.append(point)
        doc['hist'] = hist[-HIST_MAX:]
        out = 'novig wallet: read'
    except Exception as e:
        doc['error'] = safe_error(e)[:80]
        out = 'novig wallet: %s' % doc['error']
    if reader.blocked:                                   # 451/423: stay away from Novig, like the bot itself does
        doc['blocked'] = {'code': reader.blocked, 'at': int(now), 'run': env.get('NOVIG_RUN_ID')}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.tmp', 'w') as f:
        json.dump(doc, f)
    os.replace(path + '.tmp', path)
    return out


def wallet(data_root, now=None, environ=None, http=None):
    """The bot wallet between locks, at most every WALLET_S, so the Plays tab has a balance all day and not only after a lock. Called after the lock step.
    Only while live is on (off or disconnected means the key is not used), never beside a bot pass, never while Novig has blocked this run. It does not take
    _running: a slow read must not make the next lock skip its orders. Returns a status line, or None when there was nothing to do."""
    e = os.environ if environ is None else environ
    now = time.time() if now is None else now
    if not data_root or not live_wanted(e):
        return None
    path = os.path.join(data_root, WALLET_FILE)
    doc = _load_json(path)
    if now - (doc.get('tried') or 0) < WALLET_S or _running.locked():
        return None
    st = S.read_remote(data_root)
    if st is None or not st['live']:
        return None
    env = {'NOVIG_HOST': HOST, 'NOVIG_KEY_ID': e['NOVIG_KEY_ID'], 'NOVIG_ALLOW_PRODUCTION': e.get('NOVIG_ALLOW_PRODUCTION', ''),
           'NOVIG_RUN_ID': e.get('GITHUB_RUN_ID', ''), 'NOVIG_SETTINGS_T': str(st['t'])}
    if any(engine.still_blocked(b, env, now) for b in (doc.get('blocked'), _load_json(os.path.join(data_root, LIVE_LEDGER)).get('blocked'))):
        return None
    if not _reading.acquire(blocking=False):
        return None
    box = {}

    def work():
        tmp = None
        try:
            tmp = tempfile.mkdtemp(prefix='novig-wallet-')
            box['out'] = read_wallet(path, dict(env, NOVIG_KEY_PATH=_key_file(e['NOVIG_KEY_PEM'], tmp)), now, http)
        except BaseException as x:
            box['out'] = 'novig wallet skipped %s' % type(x).__name__
        finally:
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)
            _reading.release()

    th = threading.Thread(target=work, name='novig-wallet', daemon=True)
    th.start()
    th.join(WALLET_JOIN_S)
    return box.get('out', 'novig wallet: still reading after %ds' % WALLET_JOIN_S)


def finish(th, timeout=JOIN_S):
    """Wait for the thread, at most `timeout` seconds, and print what it did. A slow run keeps going in the background."""
    if th is None:
        return None
    th.join(timeout)
    out = th.box.get('out') if not th.is_alive() else 'novig still running after %ds' % timeout
    print(out, flush=True)
    return out
