"""The bot's own record, one JSON file, local and git-ignored. Novig's clientId is not an idempotency key (the exchange never checks it for
uniqueness, so a replay places a second order), so this ledger is the only guard: one row per (mode, player, stat, line, side), and a row that exists
blocks another order for that prop in that mode, across runs."""
import time

from scripts.polymarket_bot.ledger import load, save, spent, summary    # noqa: F401  (same file format and helpers)
from scripts.polymarket_bot.match import norm_name

DEF = 'novig-bot/state/ledger.json'


def prop_key(prop):
    return '%s|%s|%s|%s' % (norm_name(prop['name']), prop['mkt'], float(prop['line']), prop['side'])


def key(mode, prop):
    return mode + '|' + prop_key(prop)


def settle(led, plays_doc, mode):
    """Mark filled rows won, lost or void from the Play ledger. 1 contract pays 1 cent, so dollars = contracts x price / 100. A row whose fill was not
    confirmed (the order was queued, not reported filled) is settled as if filled in full at its limit price: the worst case for a loss."""
    plays = plays_doc.get('plays') or {}
    n = 0
    for r in led['rows'].values():
        if r.get('mode') != mode or r.get('settled') or not r.get('filled'):
            continue
        st = (plays.get(r['play_id']) or {}).get('status')
        if st not in ('won', 'lost', 'void'):
            continue
        c, fee = r['filled'], r['avg_fee']
        px = r['limit'] if r.get('unconfirmed') else r['avg_px']
        pnl = (c * (1 - px) - c * fee) / 100 if st == 'won' else (-c * px - c * fee) / 100 if st == 'lost' else 0.0
        r.update(settled=True, result=st, pnl_usd=round(pnl, 4), settled_at=int(time.time()))
        n += 1
    return n
