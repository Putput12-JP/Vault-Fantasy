"""One pass: read open plays, match them to Polymarket US markets, price against the book, apply the caps,
then log a dry-run row or (only with --live, live_allowed and keys) place an IOC limit order.

    python3 -m scripts.polymarket_bot            # dry run, public data only, no keys
    python3 -m scripts.polymarket_bot report     # record so far, settled from the Play ledger
    python3 -m scripts.polymarket_bot serve      # read-only local status for the Plays page
    python3 -m scripts.polymarket_bot --live     # real orders: see polymarket-bot/README.md first
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

from . import config as C
from . import feed, ledger as L, match, play_set, pricing
from .http import GATEWAY, PLAYS_URL, get_json

ET = timezone(timedelta(hours=-5))    # night bucket only; a one-hour DST slip cannot move a game between nights


def night_of(start):
    return datetime.fromtimestamp(start, ET).strftime('%Y-%m-%d')


class Gateway:
    def __init__(self, fetch=get_json):
        self.fetch = fetch
        self._events = None
        self._detail = {}

    def events(self):
        if self._events is None:
            self._events = self.fetch(GATEWAY + '/v2/leagues/nba/events?limit=60').get('events') or []
        return self._events

    def detail(self, slug):
        if slug not in self._detail:
            d = self.fetch(GATEWAY + '/v1/events/slug/' + slug)
            self._detail[slug] = (d.get('event') or d).get('markets') or []
        return self._detail[slug]

    def book(self, slug):
        return self.fetch(GATEWAY + '/v1/markets/' + slug + '/book')


def decide(play, trg, cfg, led, gw, now, mode, halted):
    """Returns a row dict (with 'action': 'order' | 'skip') for one play."""
    pid = play['id']
    pr = play['prop']
    row = {'play_id': pid, 'trigger': trg, 'mode': mode, 'name': pr['name'], 'mkt': pr['mkt'], 'line': pr['line'],
           'side': pr['side'], 'start': play['start']}
    prev = led['rows'].get(L.key(pid, mode))
    if prev:
        if mode == 'dry' or prev.get('unconfirmed') or prev.get('settled') or prev.get('attempts', 0) >= cfg['max_attempts_per_play'] \
                or prev.get('filled'):
            return dict(row, action='skip', why='already handled')
    mins = (play['start'] - now) / 60
    if mins < cfg['min_minutes_before_start'] or mins > cfg['max_hours_before_start'] * 60:
        return dict(row, action='skip', why='outside the time window (%.0f min to start)' % mins)
    n, outcome = match.ladder_n(pr['line'], pr['side'])
    if n is None:
        return dict(row, action='skip', why=outcome)
    types = dict(match.SPORT_TYPE, **(cfg.get('sports_market_types') or {}))
    if pr['mkt'] not in types:
        return dict(row, action='skip', why='no Polymarket market type for %s' % pr['mkt'])
    cands = []
    for e in match.pick_event(gw.events(), play['start']):
        cands += [(e, m) for m in match.find_market(gw.detail(e['slug']), pr['name'], pr['mkt'], n, types)]
    if len(cands) != 1:
        return dict(row, action='skip', why='%d matching markets' % len(cands))
    ev, mk = cands[0]
    p_logged = ((play.get('first') or {}).get('price') or {}).get('p')
    if not p_logged:
        return dict(row, action='skip', why='no logged price')
    coef = pricing.coef_for(mk, cfg['fee'])
    fee_fn = lambda px: pricing.fee_per_contract(px, coef, cfg['fee']['taker_rebate'])
    levels = pricing.ask_levels(gw.book(mk['slug']), outcome)
    caps = cfg['caps']
    room = min(caps['max_per_play_usd'],
               caps['max_per_market_usd'] - L.spent(led, mode, lambda r: r.get('slug') == mk['slug']),
               caps['max_per_night_usd'] - L.spent(led, mode, lambda r: night_of(r['start']) == night_of(play['start'])),
               caps['max_open_usd'] - L.spent(led, mode, lambda r: r.get('filled') and not r.get('settled')))
    row.update(slug=mk['slug'], event=ev['slug'], outcome=outcome, p_logged=p_logged, fee_coef=coef, t=int(now))
    if halted:
        return dict(row, action='skip', why=halted)
    if room < 1:
        return dict(row, action='skip', why='cap reached')
    stake = cfg['unit_usd'] * float(cfg['triggers'][trg].get('weight', 1.0))
    qty, limit, avg, fee, why = pricing.plan_fill(levels, p_logged, stake, room, fee_fn,
                                                  cfg['min_price'], cfg['max_price'])
    if why:
        best = levels[0] if levels else None
        return dict(row, action='skip', why=why, best_ask=float(best[0]) if best else None)
    return dict(row, action='order', qty=qty, limit=limit, avg_px=round(avg, 4), avg_fee=round(fee, 4),
                cost_usd=round(qty * (avg + fee), 2))


def run(args, fetch=get_json, now=None, placer=None, official_fn=play_set.official_ids):
    cfg = C.load(args.config)
    mode = 'live' if args.live else 'dry'
    if args.live:
        if not cfg['live_allowed']:
            print('live_allowed is false in the config. Refusing.', file=sys.stderr)
            return 2
        if not (os.environ.get('POLYMARKET_KEY_ID') and os.environ.get('POLYMARKET_SECRET_KEY')):
            print('POLYMARKET_KEY_ID and POLYMARKET_SECRET_KEY must be set. Refusing.', file=sys.stderr)
            return 2
    now = now or time.time()
    if args.plays:
        with open(args.plays) as f:
            doc = json.load(f)
    else:
        doc = fetch(PLAYS_URL)
    led = L.load(args.state)
    L.settle(led, doc, mode)
    halted = 'kill switch' if cfg['kill_switch'] else None
    lost_today = -sum(r['pnl_usd'] for r in led['rows'].values()
                      if r.get('mode') == mode and r.get('settled') and now - r.get('settled_at', 0) < 86400
                      and r['pnl_usd'] < 0)
    if not halted and lost_today >= cfg['caps']['daily_loss_stop_usd']:
        halted = 'daily loss stop ($%.2f lost in 24h)' % lost_today
    gw = Gateway(fetch)
    cl = placer or (None if mode == 'dry' else __import__('scripts.polymarket_bot.exec_live', fromlist=['x']).client())
    out = []
    official = official_fn(doc)
    if official is None:
        print('could not compute the official Plays set (node + sharp-money/v2/gates.js). Trading nothing.', file=sys.stderr)
    for play, trg in feed.open_plays(doc, cfg, now, official):
        try:
            row = decide(play, trg, cfg, led, gw, now, mode, halted)
        except Exception as e:      # one bad play must not stop the others
            row = {'play_id': play.get('id'), 'trigger': trg, 'action': 'skip', 'why': 'error: %s' % e}
        out.append(row)
        if row['action'] != 'order':
            continue
        key = L.key(row['play_id'], mode)
        if mode == 'dry':
            led['rows'][key] = dict(row, filled=0, dry_qty=row['qty'], attempts=0)
            continue
        from . import exec_live
        body, resp = exec_live.place(cl, row['slug'], row['outcome'], row['limit'], row['qty'])
        fl = exec_live.filled_from(resp)
        r = dict(row, attempts=(led['rows'].get(key) or {}).get('attempts', 0) + 1, order=body, response=resp)
        if fl is None:
            r.update(unconfirmed=True, filled=0)
        else:
            r.update(filled=fl[0], avg_px=round(fl[1], 4) if fl[0] else row['avg_px'])
            r['cost_usd'] = round(r['filled'] * (r['avg_px'] + row['avg_fee']), 2)
        led['rows'][key] = r
    led['last_run'], led['last_mode'] = int(now), mode
    L.save(args.state, led)
    for r in out:
        print(('ORDER ' if r['action'] == 'order' else 'skip  ') + '%-8s %-22s %s %s %s %s' % (
            r.get('trigger'), r.get('name', ''), r.get('mkt', ''), r.get('side', ''), r.get('line', ''),
            ('%d @ <=%.2f (cost $%.2f)' % (r['qty'], r['limit'], r['cost_usd'])) if r['action'] == 'order' else r['why']))
    print('mode=%s plays=%d orders=%d %s' % (mode, len(out), sum(r['action'] == 'order' for r in out), halted or ''))
    return 0


def report(args):
    led = L.load(args.state)
    try:
        doc = get_json(PLAYS_URL) if not args.plays else json.load(open(args.plays))
        for mode in ('dry', 'live'):
            L.settle(led, doc, mode)
        L.save(args.state, led)
    except Exception as e:
        print('could not refresh settlements: %s' % e, file=sys.stderr)
    for mode in ('live', 'dry'):
        n = sum(1 for r in led['rows'].values() if r.get('mode') == mode)
        print('%s: %d rows, filled: %s' % (mode, n, json.dumps(L.summary(led, mode))))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog='polymarket_bot')
    ap.add_argument('cmd', nargs='?', default='run', choices=['run', 'report', 'serve'])
    ap.add_argument('--live', action='store_true')
    ap.add_argument('--config', default='polymarket-bot/config.json')
    ap.add_argument('--state', default=L.DEF)
    ap.add_argument('--plays', default=None, help='local v2_plays.json instead of the published one')
    ap.add_argument('--port', type=int, default=8765)
    ap.add_argument('--origin', action='append', default=[], help='extra site allowed to read the local status')
    args = ap.parse_args(argv)
    if args.cmd == 'serve':
        from .server import serve
        serve(args.config, args.state, args.port, args.origin)
        return 0
    return report(args) if args.cmd == 'report' else run(args)
