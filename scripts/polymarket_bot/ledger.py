"""The bot's own record, one JSON file. Rows are keyed by play id and mode, so a dry run never blocks or
counts against a live run, and a play is never ordered twice. Local state: it is git-ignored."""
import json
import os
import time

DEF = 'polymarket-bot/state/ledger.json'


def load(path):
    if not os.path.exists(path):
        return {'v': 1, 'rows': {}}
    with open(path) as f:
        return json.load(f)


def save(path, led):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(led, f, indent=1, sort_keys=True)
    os.replace(tmp, path)


def key(play_id, mode):
    return mode + '|' + play_id


def spent(led, mode, pred):
    return sum(r.get('cost_usd', 0) for r in led['rows'].values() if r.get('mode') == mode and pred(r))


def settle(led, plays_doc, mode):
    """Mark filled rows won, lost or void from the Play ledger. P&L is net of the modelled fee."""
    plays = plays_doc.get('plays') or {}
    n = 0
    for r in led['rows'].values():
        if r.get('mode') != mode or r.get('settled') or not r.get('filled'):
            continue
        st = (plays.get(r['play_id']) or {}).get('status')
        if st not in ('won', 'lost', 'void'):
            continue
        c = r['filled']
        if st == 'won':
            pnl = c * (1 - r['avg_px']) - c * r['avg_fee']
        elif st == 'lost':
            pnl = -c * r['avg_px'] - c * r['avg_fee']
        else:
            pnl = 0.0
        r.update(settled=True, result=st, pnl_usd=round(pnl, 4), settled_at=int(time.time()))
        n += 1
    return n


def summary(led, mode):
    rows = [r for r in led['rows'].values() if r.get('mode') == mode and r.get('filled')]
    out = {}
    for t in sorted({r['trigger'] for r in rows}) + ['all']:
        rs = [r for r in rows if t == 'all' or r['trigger'] == t]
        done = [r for r in rs if r.get('settled') and r['result'] in ('won', 'lost')]
        cost = sum(r['cost_usd'] for r in done)
        pnl = sum(r['pnl_usd'] for r in done)
        out[t] = {'trades': len(rs), 'settled': len(done), 'won': sum(r['result'] == 'won' for r in done),
                  'pnl_usd': round(pnl, 2), 'roi': round(pnl / cost, 4) if cost else None}
    return out
