"""The bot's own record, one JSON file, local and git-ignored. Novig's clientId is not an idempotency key (the exchange never checks it for
uniqueness, so a replay places a second order), so this ledger is the first guard: one row per (mode, night, player, stat, line, side), and a row that
exists blocks another order for that prop that night, across runs. The night is part of the key so the same prop can be bought again in a later game."""
import time

from scripts.polymarket_bot import ledger as _PL
from scripts.polymarket_bot.engine import night_of
from scripts.polymarket_bot.ledger import save, spent, summary    # noqa: F401  (same file format and helpers)
from scripts.polymarket_bot.match import norm_name

DEF = 'novig-bot/state/ledger.json'


def prop_key(prop):
    if prop.get('gk') or prop.get('kind') == 'book':
        return 'game|%s|%s|%s' % (prop.get('gk') or norm_name(prop.get('name', '')), prop.get('mkt') or prop.get('m') or '', prop.get('side') or '')
    return '%s|%s|%s|%s' % (norm_name(prop['name']), prop['mkt'], float(prop['line']), prop['side'])


def key(mode, prop, start):
    return '%s|%s|%s' % (mode, night_of(start), prop_key(prop))


def load(path):
    """The ledger, with rows written before Dec 22 2026 (keys without the night) moved to today's key. Every row stores what its key needs."""
    led = _PL.load(path)
    rows = {}
    for k, r in led['rows'].items():
        try:
            k = key(r['mode'], r, r['start'])
        except (KeyError, TypeError, ValueError):
            pass
        rows[k] = r
    led['rows'] = rows
    return led


def _results(docs, want):
    """{prop key with night: status} of the settled NBA props in docs that `want` asks for."""
    out = {}
    for d in docs:
        for p in (d.get('plays') or {}).values():
            if not isinstance(p, dict) or p.get('status') not in ('won', 'lost', 'void') or p.get('sport') != 'nba' or not p.get('prop'):
                continue
            try:
                k = key('', p['prop'], p['start'])
            except (KeyError, TypeError, ValueError):
                continue
            if k in want:
                out.setdefault(k, p['status'])
    return out


def unsettle(row):
    """Drop a result that was worked out before the fill was known."""
    for k in ('settled', 'result', 'pnl_usd', 'settled_at', 'pnl_unknown'):
        row.pop(k, None)


def settle(led, plays_doc, mode, more=None):
    """Mark filled rows won, lost or void from the Play ledger. 1 contract pays 1 cent, so dollars = contracts x price / 100. A row whose fill was not
    confirmed (the order was queued, not reported filled) is settled as if filled in full at its limit price: the worst case for a loss.
    more(): the other graded ledgers (watch, passed). A bet the page's cap cut is graded there, not on the Plays ledger; read only when one is open."""
    plays = plays_doc.get('plays') or {}
    n = 0
    todo = [r for r in led['rows'].values() if r.get('mode') == mode and not r.get('settled') and r.get('filled')]
    off = {key('', r, r['start']) for r in todo if r['play_id'] not in plays and r.get('start') and r['start'] < time.time()}
    other = _results([plays_doc] + list(more()), off) if off and more else {}
    for r in todo:
        st = (plays.get(r['play_id']) or {}).get('status') or (other.get(key('', r, r['start'])) if other else None)
        if st not in ('won', 'lost', 'void'):
            continue
        c, fee = r['filled'], r['avg_fee']
        px = r['limit'] if r.get('unconfirmed') else r['avg_px']
        pnl = (c * (1 - px) - c * fee) / 100 if st == 'won' else (-c * px - c * fee) / 100 if st == 'lost' else 0.0
        r.update(settled=True, result=st, pnl_usd=round(pnl, 4), settled_at=int(time.time()))
        if st == 'void' and mode == 'live':
            r['pnl_unknown'] = True                       # Novig pays a voided prop at its market value (FMV), not the stake back: the $0 here is not a real result
        n += 1
    return n
