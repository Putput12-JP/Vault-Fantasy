"""The Novig bot inside the NBA recorder, at the T-15 lock. DRY RUN ONLY.

nba/scripts/lock_v2_plays.py calls start() the moment a lock poll has written the Plays ledger, before that ledger is published,
so the bot prices each play seconds after it locks instead of waiting for the published file. It runs on a thread next to the
publish and finish() waits for it, with a cap, so it can never hold the lock up for long or stop the recorder.

Hard dry: `live` is fixed False here, no key is ever passed, and the engine's dry path never imports the order code. It reads
Novig's public production books (keyless) so the would-buy prices are real; the paper exchange has empty books.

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

from . import engine, ledger as L

HOST = 'https://api.novig.com'
LEDGER = os.path.join('novig', 'bot_dry_ledger.json')     # under the recorder's nba-data root; the recorder already commits novig/
JOIN_S = 90


class _Args:
    live = False                                        # never True here

    def __init__(self, plays, state, config):
        self.plays, self.state, self.config = plays, state, config


def run(plays_path, poll_t, state_path, config=None, fetch=get_json, official_fn=None, now=None, pace=0.1):
    """One dry pass over the Plays ledger at plays_path. Returns a short status line. Raises only on a bug in the caller's paths."""
    before = set(L.load(state_path)['rows'])
    kw = {} if official_fn is None else {'official_fn': official_fn}
    t0 = now if now is not None else time.time()
    engine.run(_Args(plays_path, state_path, config if config and os.path.isfile(config) else None), fetch=fetch, now=t0,
               env={'NOVIG_HOST': HOST}, pace=pace, **kw)
    led = L.load(state_path)
    new = [k for k in led['rows'] if k not in before]
    for k in new:
        r = led['rows'][k]
        qt = r.get('quote_t') or t0
        r.update(poll_t=int(poll_t), quote_s=round(qt - poll_t, 1), at='lock')
    if new:
        L.save(state_path, led)
    return 'novig dry: %d would-buy, %d skips' % (len(new), len(led.get('last_skips') or []))


def start(plays_path, poll_t, data_root, workspace):
    """Copy the ledger (the caller deletes its temp dir) and price it on a thread. Returns the thread, or None."""
    if not data_root or not os.path.isfile(plays_path):
        return None
    tmp = tempfile.mkdtemp(prefix='novig-dry-')          # outside nba-data, so a slow run never leaves the copy in a commit
    snap = os.path.join(tmp, 'v2_plays.json')
    shutil.copy(plays_path, snap)
    state = os.path.join(data_root, LEDGER)
    config = os.path.join(workspace, 'novig-bot', 'config.json')
    box = {}

    def work():
        try:
            box['out'] = run(snap, poll_t, state, config)
        except BaseException as e:                       # a dry run must never take the lock down
            box['out'] = 'novig dry skipped %s %s' % (type(e).__name__, str(e)[:200])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    th = threading.Thread(target=work, name='novig-dry', daemon=True)
    th.box = box
    th.start()
    return th


def finish(th, timeout=JOIN_S):
    """Wait for the thread, at most `timeout` seconds, and print what it did. A slow run keeps going in the background."""
    if th is None:
        return None
    th.join(timeout)
    out = th.box.get('out') if not th.is_alive() else 'novig dry still running after %ds' % timeout
    print(out, flush=True)
    return out
