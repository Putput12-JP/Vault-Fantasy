"""One pass: read open plays from the official NBA Plays set, match each to a Novig player-prop market, price against the book, apply the caps,
then log a dry-run row or (only with every live gate open) place an IOC limit order on the Novig exchange.

    python3 -m scripts.novig_bot            # dry run, public data only, no keys
    python3 -m scripts.novig_bot report     # record so far, settled from the Play ledger
    python3 -m scripts.novig_bot --live     # orders: see novig-bot/README.md first
    python3 -m scripts.novig_bot check      # (or --check-auth) are the keys set, does the signature verify, read balance/positions/orders/fills
    python3 -m scripts.novig_bot serve      # read-only local status for the Plays page, 127.0.0.1:8766

The play set, the triggers and the nba-7preset caps are the Polymarket bot's own (scripts/polymarket_bot: play_set, feed, preset7), not copies.
Public reads go to NOVIG_HOST, the host the orders go to: Paper and Production carry different event and outcome ids."""
import argparse
import json
import sys
import time
import urllib.parse
import uuid

from scripts.polymarket_bot import feed, play_set
from scripts.polymarket_bot.engine import night_of
from scripts.polymarket_bot.http import PLAYS_URL, get_json
from scripts.polymarket_bot.pricing import plan_fill

from . import config as C
from . import ledger as L
from .safe_error import safe_error
from . import markets as M
from . import pool as P

PUBLIC = '/v3/public/catalog'


class Catalog:
    """Public catalog reads (keyless), paced, cached for the run."""
    def __init__(self, host, fetch=get_json, pace=0.3, sleep=time.sleep):
        self.host, self.fetch, self.pace, self.sleep = host, fetch, pace, sleep
        self._events = {}
        self._markets = {}
        self.calls = 0

    def _get(self, path):
        self.calls += 1
        if self.pace and self.calls > 1:
            self.sleep(self.pace)
        return self.fetch(self.host + PUBLIC + path)

    def _pages(self, path, cap=6):
        out, after = [], None
        for _ in range(cap):
            d = self._get(path + ('&after=' + urllib.parse.quote(after) if after else ''))
            out += d.get('items') or []
            after = d.get('next')
            if not after or not d.get('items'):
                break
        return out

    def events(self, league='NBA'):
        if league not in self._events:
            self._events[league] = self._pages('/events?league=%s&limit=200' % league)
        return self._events[league]

    def markets(self, event_id):
        if event_id not in self._markets:
            self._markets[event_id] = self._pages('/markets?event=%s&limit=1000' % event_id)
        return self._markets[event_id]

    def book(self, market_id):
        return self._get('/markets/%s/book' % market_id)


# One-off execution test overrides (Dec 21 any-price, Dec 22 first-order) are retired now that live fills are verified.
ANY_PRICE_NIGHTS = set()
FIRST_ORDER_NIGHTS = set()
FIRST_ORDER_OVER = 0.10
FIRST_ORDER = 'first order (Dec 22 only)'


def night_cap_usd(cfg, led, mode, night):
    """Effective nightly gross spend cap: base max_per_night_usd plus same-night settled net profit (never negative), capped at max_per_night_profit_usd."""
    caps = cfg['caps']
    base = caps['max_per_night_usd']
    hi = caps.get('max_per_night_profit_usd')
    if not hi or hi <= base:
        return base
    won_net = sum(r.get('pnl_usd', 0.0) for r in led['rows'].values()
                  if r.get('mode') == mode and r.get('settled') and r.get('start') and night_of(r['start']) == night)
    return min(hi, base + max(0.0, won_net))


def _row_meta(play):
    """Extract normalized (is_book, name, mkt, line, side, gid_or_gk, key_obj) for a prop or game-line play."""
    if play.get('kind') == 'book' or (not play.get('prop') and play.get('game')):
        gm = play.get('game') or {}
        f = play.get('first') or {}
        mkt = gm.get('m') or ''
        line = gm.get('hline') if mkt == 'sp' else gm.get('line')
        name = f.get('title') or ('%s @ %s %s %s' % (gm.get('away', ''), gm.get('home', ''), mkt, gm.get('side', '')))
        key_obj = {'gk': gm.get('gk') or play.get('id'), 'mkt': mkt, 'side': gm.get('side'), 'line': None, 'name': name}
        return True, name, mkt, line, gm.get('side'), gm.get('gk'), key_obj
    pr = play['prop']
    return False, pr['name'], pr['mkt'], pr['line'], pr['side'], pr.get('gid'), pr


def decide(play, trg, cfg, led, cat, now, mode, halted):
    """Returns a row dict (with 'action': 'order' | 'skip') for one play."""
    pid = play['id']
    sport = play.get('sport') or 'nba'
    is_book, name, mkt, line, side, gid, key_obj = _row_meta(play)
    row = {'play_id': pid, 'trigger': trg, 'mode': mode, 'sport': sport, 'kind': 'book' if is_book else 'prop',
           'name': name, 'mkt': mkt, 'line': line, 'side': side, 'start': play['start']}
    if is_book:
        if key_obj.get('gk'):
            row['gk'] = key_obj['gk']
        gm = play.get('game') or {}
        if gm.get('away'):
            row['away'] = gm['away']
        if gm.get('home'):
            row['home'] = gm['home']
    else:
        pr = play.get('prop') or {}
        if pr.get('gid'):
            row['gid'] = pr['gid']
        if pr.get('espnId') is not None:
            row['espnId'] = pr['espnId']
        if pr.get('team'):
            row['team'] = pr['team']
    prev = led['rows'].get(L.key(mode, key_obj, play['start']))
    if prev and (mode == 'dry' or prev.get('unconfirmed') or prev.get('settled') or prev.get('filled')
                 or prev.get('attempts', 0) >= cfg['max_attempts_per_play']):
        return dict(row, action='skip', why='already handled')       # one order per (player, stat, line, side), that night, across runs
    mins = (play['start'] - now) / 60
    if mins < cfg['min_minutes_before_start'] or mins > cfg['max_hours_before_start'] * 60:
        return dict(row, action='skip', why='outside the time window (%.0f min to start)' % mins)
    league = M.LEAGUE.get(sport)
    if not league:
        return dict(row, action='skip', why='no Novig league for %s' % sport)
    if is_book:
        if mkt not in M.GAME_TYPE:
            return dict(row, action='skip', why='no Novig game market type for %s' % mkt)
        cands = []
        gm = play.get('game') or {}
        title = (play.get('first') or {}).get('title')
        for e in M.pick_events(cat.events(league), play['start']):
            cands += [(e, m) for m in M.find_game_markets(e, cat.markets(e['eventId']), gm, title=title)]
    else:
        if not M.stat_type(mkt, sport):
            return dict(row, action='skip', why='no Novig market type for %s' % mkt)
        cands = []
        for e in M.pick_events(cat.events(league), play['start']):
            cands += [(e, m) for m in M.find_markets(cat.markets(e['eventId']), name, mkt, line, sport=sport)]
    if len(cands) != 1:
        return dict(row, action='skip', why='%d matching markets' % len(cands))
    ev, mk = cands[0]
    p_logged = ((play.get('first') or {}).get('price') or {}).get('p')
    if not p_logged:
        return dict(row, action='skip', why='no logged price')
    buy, other = M.outcome_ids(mk, side)
    coef = M.fee_coef(mk, cfg['fee'])
    rebate = float(cfg['fee']['taker_rebate'])
    fee_fn = lambda px: coef * px * (1 - px) * (1 - rebate)
    levels = M.ask_levels(cat.book(mk['marketId']), other)
    caps = cfg['caps']
    room = min(caps['max_per_play_usd'],
               caps['max_per_market_usd'] - L.spent(led, mode, lambda r: r.get('market_id') == mk['marketId']),
               night_cap_usd(cfg, led, mode, night_of(play['start'])) - L.spent(led, mode, lambda r: night_of(r['start']) == night_of(play['start'])),
               caps['max_open_usd'] - L.spent(led, mode, lambda r: r.get('filled') and not r.get('settled')))
    # The most the bot pays (price + fee): the play's stored model fair plus cfg fair_buffer when it has one (owner's rules: Dec 21 2026, buy up to fair even
    # above the sportsbook price the play was logged at; Dec 22, allow a small buffer over it), else the logged price as before. Never an invented number.
    f = play.get('first') or {}
    tc = (cfg.get('triggers') or {}).get(trg) or {}
    if trg == 'nba_steam' and isinstance(play.get('_steam_ex'), (int, float)) and 0 < play['_steam_ex'] < 1:
        base_fair = float(play['_steam_ex'])
        ceiling_src = 'steam'
        buf = C.buffer_of(tc.get('max_slip', 0.015))
        min_edge = 0.0
        max_px = float(tc.get('max_price', 0.70))
        ceiling = min(base_fair + buf, max_px + 0.02, 1.0)
    else:
        if isinstance(play.get('_pin_fair'), (int, float)) and 0 < play['_pin_fair'] < 1:
            fair = float(play['_pin_fair'])
        else:
            fair = f['fair'] if f.get('fair') is not None else (f['m6Fair'] if f.get('m6Fair') is not None else f.get('fairMean'))
            sharp_fair = f.get('fairMean')
            if isinstance(fair, (int, float)) and isinstance(sharp_fair, (int, float)) and 0 < sharp_fair < fair:
                fair = sharp_fair
        base_fair, ceiling_src = (float(fair), 'fair') if isinstance(fair, (int, float)) and 0 < fair < 1 else (p_logged, 'logged')
        raw_buf = tc['fair_buffer'] if 'fair_buffer' in tc else cfg.get('fair_buffer', 0.0)
        buf = C.buffer_of(raw_buf) if ceiling_src == 'fair' else 0.0
        raw_min = play['_min_edge'] if play.get('_min_edge') is not None else tc.get('min_edge', 0.0)
        min_edge = C.buffer_of(raw_min) if ceiling_src == 'fair' else 0.0
        if play.get('first_order') and ceiling_src == 'fair' and night_of(play['start']) in FIRST_ORDER_NIGHTS:
            buf, min_edge, ceiling_src = FIRST_ORDER_OVER, 0.0, FIRST_ORDER
        ceiling = min(max(0.0, base_fair + buf - min_edge), 1.0)
    if night_of(play['start']) in ANY_PRICE_NIGHTS:     # owner's execution test: buy whatever the price (still min/max_price and the $ caps)
        ceiling, ceiling_src = 1.0, 'any price (test night)'
    row.update(market_id=mk['marketId'], event_id=ev['eventId'], outcome_id=buy, p_logged=p_logged, p_ceiling=round(ceiling, 4),
               ceiling_src=ceiling_src, fair_buffer=buf, min_edge=min_edge, fee_coef=coef, t=int(now), rule=play.get('rule'))
    if gid:
        row['gid'] = gid
    if halted:
        return dict(row, action='skip', why=halted)
    if room < 1:
        return dict(row, action='skip', why='cap reached')
    if not levels:
        return dict(row, action='skip', why='no ask (book empty or one-sided)')
    stake = cfg['unit_usd'] * float(cfg['triggers'][trg].get('weight', 1.0))
    mult = edge_mult(cfg, play, ceiling_src, base_fair, levels, fee_fn, led=led, mode=mode)
    stake *= mult
    # plan_fill works in price units per $1 contract; a Novig contract pays 1 cent, so dollars x 100 in, and dollars = units / 100 out.
    qty, limit, avg, fee, why = plan_fill(levels, ceiling, stake * 100, room * 100, fee_fn, cfg['min_price'], cfg['max_price'])
    if not why and mult > 1.0 and ceiling_src == 'fair':
        eff_mult = edge_mult(cfg, play, ceiling_src, base_fair, [(avg, qty)], lambda _p: fee, led=led, mode=mode)
        if eff_mult < mult:
            mult = eff_mult
            stake = cfg['unit_usd'] * float(cfg['triggers'][trg].get('weight', 1.0)) * mult
            qty, limit, avg, fee, why = plan_fill(levels, ceiling, stake * 100, room * 100, fee_fn, cfg['min_price'], cfg['max_price'])
    if not why and round(qty * (avg + fee) / 100, 2) < 1.0:
        why = 'less than $1 available under ceiling'
    if why:
        mc = cfg.get('maker') or {}
        if ceiling_src == 'fair' and mc.get('min_edge') is not None:
            maker_min_edge = C.buffer_of(mc['min_edge'])
            maker_cap = min(max(0.0, base_fair + buf - maker_min_edge), base_fair, 1.0)
        else:
            maker_min_edge = min_edge
            maker_cap = min(ceiling, base_fair) if ceiling_src == 'fair' else ceiling
        mk_ord = plan_maker(cfg, play, trg, maker_cap, base_fair, ceiling_src, levels, room, now, led=led, mode=mode)
        if mk_ord:
            return dict(row, p_ceiling=round(maker_cap, 4), min_edge=maker_min_edge, **mk_ord)
        if ceiling_src == 'fair':
            if min_edge > 0:
                why = 'no ask at least %g pt under fair' % (min_edge * 100)
            else:
                why = 'no ask within %g pt of the fair price' % (buf * 100) if buf else 'no ask at or under the fair price'
        return dict(row, action='skip', why=why, best_ask=float(levels[0][0]))
    px = M.snap_down(limit)
    # net = what the play is worth to us minus what it costs, so a play bought inside the buffer shows a small minus
    return dict(row, action='order', tif='IOC', net=round(base_fair - avg - fee, 4), size_mult=mult, qty=qty, limit=float(px), price=px, avg_px=round(avg, 4), avg_fee=round(fee, 4),
                cost_usd=round(qty * (avg + fee) / 100, 2))


def plan_maker(cfg, play, trg, maker_cap, base_fair, ceiling_src, levels, room, now, led=None, mode='live'):
    """Post-Only (PO) resting maker bid fallback when best ask sits slightly above maker_cap (never above base_fair). Zero taker fee, exchange-side ttl auto-expires at T-2m."""
    mc = cfg.get('maker') or {}
    if not mc.get('enabled') or not levels:
        return None
    best_ask = float(levels[0][0])
    max_over = float(mc.get('max_over_ceiling', 0.02))
    if best_ask > maker_cap + max_over + 1e-9:
        return None
    cancel_s = int(mc.get('cancel_before_start_s', 120))
    min_ttl_s = int(mc.get('min_ttl_s', 60))
    ttl_s = int(play['start'] - cancel_s - now)
    if ttl_s < min_ttl_s:
        return None
    raw_bid = min(maker_cap, best_ask - 0.005)
    if raw_bid < cfg['min_price']:
        return None
    px = M.snap_down(min(raw_bid, cfg['max_price']))
    px_f = float(px)
    if not (cfg['min_price'] <= px_f <= cfg['max_price']) or px_f >= best_ask - 1e-9:
        return None
    mult = edge_mult(cfg, play, ceiling_src, base_fair, [(px_f, 1e9)], lambda _p: 0.0, led=led, mode=mode)
    stake = min(cfg['unit_usd'] * float(cfg['triggers'][trg].get('weight', 1.0)) * mult, room)
    qty = int(stake * 100 / px_f)
    cost = round(qty * px_f / 100, 2)
    if qty < 1 or cost < 1.0:
        return None
    return {'action': 'order', 'tif': 'PO', 'ttl_ms': ttl_s * 1000, 'net': round(base_fair - px_f, 4),
            'size_mult': mult, 'qty': qty, 'limit': px_f, 'price': px, 'avg_px': round(px_f, 4), 'avg_fee': 0.0, 'cost_usd': cost}


def clv_gate_open(cfg, led, mode):
    """True when realized CLV over live/mode filled rows meets clv_gate_min_n and clv_gate_min_clv (or gate is disabled via min_n <= 0)."""
    es = cfg.get('edge_sizing') or {}
    min_n = int(es.get('clv_gate_min_n') or 0)
    if min_n <= 0:
        return True
    min_clv = float(es.get('clv_gate_min_clv', 0.015))
    clvs = []
    for r in ((led or {}).get('rows') or {}).values():
        if r.get('mode') != mode or not (r.get('filled') or 0) or r.get('failed') or r.get('unconfirmed'):
            continue
        cpx = r.get('close_px')
        apx, afee = r.get('avg_px'), r.get('avg_fee')
        if isinstance(cpx, (int, float)) and isinstance(apx, (int, float)) and isinstance(afee, (int, float)):
            paid = apx + afee
            if 0 < cpx < 1 and paid > 0:
                clvs.append(cpx / paid - 1.0)
    return len(clvs) >= min_n and (sum(clvs) / len(clvs)) >= min_clv - 1e-9


def edge_mult(cfg, play, ceiling_src, fair, levels, fee_fn, led=None, mode='live'):
    """Capped edge-tiered size multiplier (1.0x / 1.5x / 2.0x), optionally gated by realized CLV and sharp fairMean confirmation."""
    es = cfg.get('edge_sizing') or {}
    if not es.get('enabled'):
        return 1.0
    if led is not None and not clv_gate_open(cfg, led, mode):
        return 1.0
    if es.get('require_sharp_confirm') and not isinstance((play.get('first') or {}).get('fairMean'), (int, float)):
        return 1.0
    max_m = max(1.0, float(es.get('max_mult', 2.0)))
    mult = 1.0
    net0 = None
    if ceiling_src == 'fair' and levels:
        ask0 = float(levels[0][0])
        net0 = fair - ask0 - fee_fn(ask0)
        if net0 >= float(es.get('t20', 0.05)) - 1e-9:
            mult = max(mult, max_m)
        elif net0 >= float(es.get('t15', 0.03)) - 1e-9:
            mult = max(mult, 1.5)
    rules = set(play.get('rules') or [])
    if 'nba-m6-edge' in rules and 'nba-7preset' in rules and net0 is not None and net0 >= float(es.get('overlap_min_edge', 0.015)) - 1e-9:
        mult = max(mult, 1.5)
    return min(mult, max_m)


UNKNOWN_WAIT_S = 60        # an IOC order matches at once; give the fills list this long before 'no fills' counts as 'not placed'


def closest_over(out, rows):
    """The qualifier closest to fair among those skipped only for their price, marked as the night's first order, or None."""
    by_id = {p['id']: p for p in rows}
    near = []
    for r in out:
        p = by_id.get(r.get('play_id'))
        if p and r.get('best_ask') and r.get('ceiling_src') == 'fair' and night_of(p['start']) in FIRST_ORDER_NIGHTS:
            a = r['best_ask']
            over = a + r['fee_coef'] * a * (1 - a) - (r['p_ceiling'] - r['fair_buffer'])
            if over <= FIRST_ORDER_OVER:
                near.append((over, p['start'], p['id'], p, r['trigger']))
    if not near:
        return None
    _, _, _, p, trg = min(near, key=lambda x: x[:3])
    return dict(p, first_order=True), trg


def reconcile(led, reader, sleep=time.sleep, now=None):
    """Look again at live orders that were sent but never confirmed, so caps, the loss stop and settlement use what really filled.
    One status read each (no waiting); anything still unclear stays unconfirmed. Returns how many rows it confirmed.
    A row graded before it was confirmed (its result assumed a full fill) is looked at too: once confirmed, its result is cleared so settle grades the real fill."""
    from . import exec_live
    now = now or time.time()
    n = 0
    for r in led['rows'].values():
        if r.get('mode') != 'live' or not r.get('unconfirmed'):
            continue
        if not r.get('order_id'):                        # no answer came back (timeout, 504): the outcome's own fills say what happened
            if not r.get('outcome_id') or now - (r.get('t') or now) < UNKNOWN_WAIT_S:
                continue
            try:
                exec_live.apply_confirm(r, exec_live.total(reader.outcome_fills(r['outcome_id'])))
                L.unsettle(r)
                n += 1
            except Exception:                            # unreadable: keep it as a full fill and look again next pass
                pass
            continue
        res = exec_live.confirm(reader, r['order_id'], r.get('qty') or r.get('filled') or 0, polls=1, sleep=sleep)
        if res is not None:
            exec_live.apply_confirm(r, res)
            L.unsettle(r)
            n += 1
    return n


BLOCK_S = 6 * 3600


def still_blocked(b, env, now):
    """True while an earlier 451/423 must keep this recorder run away from Novig: the same run (so the same server address), under 6 hours old, and the
    owner has not saved the live settings since (turning live off and on again is the all-clear)."""
    e = env or {}
    return bool(b) and b.get('run') == e.get('NOVIG_RUN_ID') and now - b.get('at', 0) < BLOCK_S and float(e.get('NOVIG_SETTINGS_T') or 0) <= b.get('at', 0)


def _open_by_outcome(reader):
    """Map {outcomeId: [open orders]} from Novig, or {} when the reader has no open_orders method (minimal test doubles)."""
    fn = getattr(reader, 'open_orders', None)
    if not fn:
        return {}
    by = {}
    for o in fn() or []:
        oid = o.get('outcomeId')
        if oid:
            by.setdefault(oid, []).append(o)
    return by


def _recovered_open(r, oo):
    """Ledger row for a resting order found on Novig with no ledger row, so caps, cancel_resting and reconcile track it."""
    q = int(oo.get('qty') or oo.get('remaining') or r.get('qty') or 0)
    px = float(oo.get('price') if oo.get('price') is not None else (r.get('limit') or 0))
    base = {x: r[x] for x in r if x not in ('action', 'why')}
    return dict(base, action='order', tif=oo.get('tif') or 'PO', order_id=oo.get('orderId'), attempts=1, unconfirmed=True,
                resting=True, recovered=True, qty=q, filled=q, limit=px, price=str(oo.get('price') or r.get('price') or ''),
                avg_px=round(px, 4), avg_fee=0.0, cost_usd=round(q * px / 100, 2),
                error='open order on Novig for this outcome with no ledger row')


def recover_lost(led, reader, rows, run_id):
    """Bets and resting orders on Novig that this ledger does not know about (a recorder run that died after an order and before its commit), put back
    before any slot is counted. Without this the next run would see an empty game and buy again. Each outcome is asked once per recorder run.
    Raises when Novig cannot be read."""
    from . import exec_live
    done = led.setdefault('fills_checked', {})
    todo = []
    for r in rows:
        oid = r.get('outcome_id')
        k = L.key('live', r, r['start']) if oid else None
        if oid and k not in led['rows'] and not (run_id and done.get(oid) == run_id):
            todo.append((r, oid, k))
    open_by = _open_by_outcome(reader) if todo else {}
    n = 0
    for r, oid, k in todo:
        got = exec_live.total(reader.outcome_fills(oid))
        if got['filled']:
            led['rows'][k] = exec_live.apply_confirm(dict({x: r[x] for x in r if x not in ('action', 'why')}, action='order', attempts=1, recovered=True,
                                                          limit=got['avg_px'], error='fills on Novig for this outcome with no ledger row'), got)
            n += 1
        elif open_by.get(oid):
            led['rows'][k] = _recovered_open(r, open_by[oid][0])
            n += 1
        if run_id:
            done[oid] = run_id
    for oid in list(done)[:-300]:
        del done[oid]
    return n


def refusal(status, code):
    """How a refused order (nothing placed) is handled: 'stop' = halt the pass and do not count an attempt, because the reason is the account, the key,
    the network or the exchange and every other play would get the same answer; 'play' = this play's own problem, counts toward its attempts."""
    from .account import ONE_MARKET                      # live only: the recorder's dry pass runs without account.py
    return 'stop' if status in (401, 403, 429, 451, 503) or code in ('INSUFFICIENT_BALANCE',) or (status == 423 and code not in ONE_MARKET) else 'play'


def cancel_resting(led, cl, host, reader, cfg, now, halted=False, delete=None, sleep=time.sleep, state_path=None, force_reasons=None):
    """Cancel resting Post-Only (PO) orders when halted, inside cancel_before_start_s of tip, or flagged in force_reasons (adverse move).
    Stops immediately on a 451/423 block so retries cannot lock the account, and persists confirmed cancels to state_path when given."""
    from . import exec_live
    from .account import block_code
    mc = cfg.get('maker') or {}
    cancel_s = int(mc.get('cancel_before_start_s', 120))
    n = 0
    for r in led['rows'].values():
        if r.get('mode') != 'live' or not r.get('unconfirmed') or r.get('tif') != 'PO' or not r.get('order_id'):
            continue
        reason = (force_reasons or {}).get(r['order_id'])
        if not halted and not reason and now < (r.get('start') or 0) - cancel_s:
            continue
        if reader and getattr(reader, 'blocked', None):
            break
        try:
            status, ans = exec_live.cancel(cl, host, r['order_id'], delete=delete)
        except Exception:
            continue
        blk = block_code(status, ans)
        if blk:
            if reader is not None:
                reader.blocked = getattr(reader, 'blocked', None) or blk
            break
        if 200 <= status < 300:
            n += 1
            if reason:
                r['cancel_reason'] = reason
        elif status != 404:
            continue
        res = exec_live.confirm(reader, r['order_id'], r.get('qty') or r.get('filled') or 0, polls=2, sleep=sleep)
        if res is not None:
            exec_live.apply_confirm(r, res)
            L.unsettle(r)
            if state_path:
                L.save(state_path, led)
    return n


def run(args, fetch=get_json, now=None, post=None, official_fn=play_set.official_ids, env=None, sleep=time.sleep, pace=0.3, http=None, live_check=None, delete=None):
    """live_check(): called right before every live order; False stops the pass (the owner turned live off after it started)."""
    t0 = time.monotonic()
    cfg = C.load(args.config, env)
    mode = 'live' if args.live else 'dry'
    host = C.host(env)
    if args.live:
        why = C.live_refusal(True, cfg, env)
        if why:
            print('%s. Refusing.' % why, file=sys.stderr)
            return 2
    now = now or time.time()
    if args.plays:
        with open(args.plays) as f:
            doc = json.load(f)
    else:
        doc = fetch(PLAYS_URL)
    led = L.load(args.state)
    reader = None
    cl = None if mode == 'dry' else __import__('scripts.novig_bot.exec_live', fromlist=['x']).client(env)
    if mode == 'live':
        from .account import CODE, Reader, block_code
        reader = Reader(env, http)
        if still_blocked(led.get('blocked'), env, now):
            reader.blocked = led['blocked']['code']       # no signed call at all this pass
        else:
            led.pop('blocked', None)
        reconcile(led, reader, sleep, now)                # before settling and before the caps: real fills, not the worst case
    L.settle(led, doc, mode, getattr(args, 'more', None))
    halted = 'kill switch' if cfg['kill_switch'] else None
    # Tonight's own games, net. Until Dec 22 2026 this summed losses by when the bot noticed them, so one night's losses stopped the next night instead.
    lost_tonight = -sum(r['pnl_usd'] for r in led['rows'].values()
                        if r.get('mode') == mode and r.get('settled') and r.get('start') and night_of(r['start']) == night_of(now))
    if not halted and lost_tonight >= cfg['caps']['daily_loss_stop_usd'] - 0.02 * cfg['unit_usd']:      # whole contracts make 3 losses a few cents under 3u
        halted = 'daily loss stop ($%.2f down tonight)' % lost_tonight
    if mode == 'live':
        from .account import ReadError
        try:
            geo = reader.geolocation()
        except ReadError as e:
            if e.reason == 'SCOPE_INSUFFICIENT':      # a trading key may not read the account's location check: let Novig judge each order (451 = refused, no money moves)
                geo = {'code': None, 'expiresAt': None, 'unread': 'not readable with this key'}
            else:
                geo = {'code': 'READ_FAILED ' + str(e.reason), 'expiresAt': None}
        led['geo'] = dict(geo, read_at=int(now))
        if geo.get('code') and not halted:            # orders would answer 451: place none, and say why
            halted = 'location check: %s' % geo['code']
        if reader.blocked:
            halted = 'Novig blocked this server or account: %s' % reader.blocked
        if not reader.blocked and any(r.get('mode') == 'live' and r.get('unconfirmed') and r.get('tif') == 'PO' and r.get('order_id') for r in led['rows'].values()):
            cancel_resting(led, cl, host, reader, cfg, now, halted=bool(halted or (live_check and not live_check())), delete=delete, sleep=sleep, state_path=args.state)
            if reader.blocked:
                halted = 'Novig blocked this server or account: %s' % reader.blocked
    cat = Catalog(host, fetch, pace, sleep)
    out = []
    best = getattr(args, 'pool', None) is not None and cfg['pick'] == 'best_price'
    if best:                                             # price every qualifier first, then buy in tip order, IOC before PO, biggest edge against fair first
        quoted = []
        for play, trg in P.plays(args.pool, cfg, mode=mode):
            try:
                row = decide(play, trg, cfg, led, cat, now, mode, halted)
            except Exception as e:
                row = {'play_id': play.get('id'), 'trigger': trg, 'action': 'skip', 'why': 'error: %s' % safe_error(e)}
            if row['action'] == 'order':
                quoted.append((play['start'], 0 if row.get('tif', 'IOC') == 'IOC' else 1, -row['net'], play['id'], play, trg, row))
            else:
                out.append(row)
        extra = closest_over(out, args.pool) if cfg.get('first_order') and mode == 'dry' and not quoted else None
        if extra:
            row = decide(extra[0], extra[1], cfg, led, cat, now, mode, halted)
            if row['action'] == 'order':
                out = [r for r in out if r.get('play_id') != extra[0]['id']]
                quoted.append((extra[0]['start'], 0 if row.get('tif', 'IOC') == 'IOC' else 1, -row['net'], extra[0]['id'], extra[0], extra[1], row))
        if mode == 'live' and not halted:
            try:
                if recover_lost(led, reader, [q[6] for q in quoted] + [r for r in out if r.get('outcome_id')], (env or {}).get('NOVIG_RUN_ID')):
                    L.save(args.state, led)
            except Exception as e:                       # cannot tell what is already bought tonight: buy nothing this pass
                halted = 'Novig blocked this server or account: %s' % reader.blocked if reader.blocked else 'could not check Novig fills: %s' % safe_error(e)
        queue = [(q[4], q[5], q[6]) for q in sorted(quoted, key=lambda q: q[:4])]
    else:
        official = official_fn(doc)
        if official is None:
            print('could not compute the official Plays set (node + sharp-money/v2/gates.js). Trading nothing.', file=sys.stderr)
        queue = [(play, trg, None) for play, trg in feed.open_plays(doc, cfg, now, official)]
    open_orders_map = None
    for play, trg, quote in queue:
        why = P.full(led, mode, play, quote['event_id']) if best else None
        if why:
            out.append(dict(quote, action='skip', why=why, best_ask=quote['price']))
            continue
        try:                                             # best price: priced again right before the order, against the slots and dollars left now
            row = decide(play, trg, cfg, led, cat, now, mode, halted)
        except Exception as e:      # one bad play must not stop the others
            row = {'play_id': play.get('id'), 'trigger': trg, 'action': 'skip', 'why': 'error: %s' % safe_error(e)}
        if row['action'] == 'order':
            row['quote_t'] = round(time.time(), 3)    # when this play was priced against the book (the recorder's lock hook times it)
        out.append(row)
        if row['action'] != 'order':
            continue
        key = L.key(mode, row, play['start'])
        if mode == 'dry':
            led['rows'][key] = dict(row, filled=0, dry_qty=row['qty'], attempts=0)
            continue
        if C.killed(cfg, env):                       # re-read before every order: the switch can be thrown mid-run
            out[-1] = dict(row, action='skip', why='kill switch')
            continue
        if live_check and not live_check():
            halted = 'live trading was turned off'
            out[-1] = dict(row, action='skip', why=halted)
            continue
        from . import exec_live
        prev_attempts = (led['rows'].get(key) or {}).get('attempts', 0)
        try:
            prior = reader.outcome_fills(row['outcome_id'])
            if open_orders_map is None:
                open_orders_map = _open_by_outcome(reader)
            open_same = open_orders_map.get(row['outcome_id']) or []
        except Exception as e:                       # cannot tell whether this outcome already filled or rests: do not risk a second order
            out[-1] = dict(row, action='skip', why='could not check Novig fills: %s' % safe_error(e))
            if reader.blocked:
                halted = 'Novig blocked this server or account: %s' % reader.blocked
            continue
        if prior:                                    # filled on Novig but not in this ledger (a lost commit): record it, place nothing
            led['rows'][key] = dict(row, attempts=prev_attempts, unconfirmed=True, filled=row['qty'], recovered=True,
                                    error='fills on Novig for this outcome with no ledger row')
            try:
                exec_live.apply_confirm(led['rows'][key], exec_live.total(prior))
            except Exception:                            # unreadable rows: stays a full fill at the limit until reconcile() can read them
                pass
            L.save(args.state, led)
            out[-1] = dict(row, action='skip', why='already filled on Novig (%d fills)' % len(prior))
            continue
        if open_same:                                # resting order on Novig with no ledger row (a lost commit): record it, place nothing
            led['rows'][key] = _recovered_open(row, open_same[0])
            led['rows'][key]['attempts'] = max(1, prev_attempts)
            L.save(args.state, led)
            out[-1] = dict(row, action='skip', why='already resting on Novig (%d open)' % len(open_same))
            continue
        if now + (time.monotonic() - t0) > play['start'] - 30:       # the window was checked when the pass began; a slow pass must not bet after tip
            out[-1] = dict(row, action='skip', why='too close to tip by the time it was priced')
            continue
        cid = str(uuid.uuid4())
        tif = row.get('tif', 'IOC')
        # On disk before it is sent: a crash from here on leaves a row that blocks a second order and that reconcile() checks against Novig's fills.
        led['rows'][key] = dict(row, attempts=prev_attempts + 1, unconfirmed=True, filled=row['qty'], client_id=cid)
        L.save(args.state, led)
        try:
            extra_kw = {'tif': tif, 'ttl_ms': row.get('ttl_ms')} if tif != 'IOC' else {}
            body, status, ans = exec_live.place(cl, host, row['outcome_id'], row['price'], row['qty'], post=post, client_id=cid, **extra_kw)
        except Exception as e:                       # sent or not, we cannot tell: block the prop until a person looks
            r = dict(row, attempts=prev_attempts + 1, unconfirmed=True, filled=row['qty'], client_id=cid, error=safe_error(e))
        else:
            r = dict(row, attempts=prev_attempts + 1, order=body, response=ans, http=status)
            if status == 201:
                oid = (ans or {}).get('orderId') if isinstance(ans, dict) else None
                r.update(unconfirmed=True, filled=row['qty'], order_id=oid)
                if oid:                              # queued is not filled: read the order's final status and its fills
                    polls = 2 if tif == 'PO' else 8
                    exec_live.apply_confirm(r, exec_live.confirm(reader, oid, row['qty'], polls=polls, sleep=sleep))
                    if tif == 'PO' and r.get('unconfirmed'):
                        r['resting'] = True
            elif 400 <= status < 500 or status == 503:   # definitely refused (Novig: a 503 changed nothing): nothing is open
                r.update(filled=0, failed=True, cost_usd=0)
                code = ans.get('code') if isinstance(ans, dict) else None
                if refusal(status, code) == 'stop':
                    r['attempts'] = prev_attempts
                    reader.blocked = reader.blocked or block_code(status, ans)
                    halted = 'Novig refused an order: %s' % (code if isinstance(code, str) and CODE.match(code) else 'http_%s' % status)
            else:
                r.update(unconfirmed=True, filled=row['qty'])
        led['rows'][key] = r
        L.save(args.state, led)
    led['last_run'], led['last_mode'], led['host'] = int(now), mode, host
    led['last_skips'] = [r for r in out if r['action'] != 'order'][:100]       # for the local status page; the ledger holds orders only
    if mode == 'live':                               # the bot wallet as of this pass, for the Plays tab's monitor (plain dollar numbers, no ids)
        try:
            from .account import snapshot
            w = snapshot(reader)
            led['wallet'] = dict({k: (round(v, 2) if isinstance(v, float) else v) for k, v in w.items() if k != 'fills_by_order'}, at=int(time.time()))
        except Exception as e:                       # keep the last good snapshot, say it is stale
            led['wallet'] = dict(led.get('wallet') or {}, error=safe_error(e)[:80])
        if reader.blocked and not led.get('blocked'):
            led['blocked'] = {'code': reader.blocked, 'at': int(now), 'run': (env or {}).get('NOVIG_RUN_ID')}
    L.save(args.state, led)
    for r in out:
        print(('ORDER ' if r['action'] == 'order' else 'skip  ') + '%-8s %-22s %s %s %s %s' % (
            r.get('trigger'), r.get('name', ''), r.get('mkt', ''), r.get('side', ''), r.get('line', ''),
            ('%d @ <=%s (cost $%.2f)' % (r['qty'], r['price'], r['cost_usd'])) if r['action'] == 'order' else r['why']))
    print('mode=%s host=%s plays=%d orders=%d %s' % (mode, host, len(out), sum(r['action'] == 'order' for r in out), halted or ''))
    return 0


def report(args):
    led = L.load(args.state)
    from . import account
    if account.configured() and any(r.get('mode') == 'live' and r.get('unconfirmed') for r in led['rows'].values()):
        try:
            print('confirmed %d sent orders' % reconcile(led, account.Reader()))
        except Exception as e:
            print('could not confirm sent orders: %s' % safe_error(e), file=sys.stderr)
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
    ap = argparse.ArgumentParser(prog='novig_bot')
    ap.add_argument('cmd', nargs='?', default='run', choices=['run', 'report', 'check', 'serve'])
    ap.add_argument('--live', action='store_true')
    ap.add_argument('--config', default='novig-bot/config.json')
    ap.add_argument('--state', default=L.DEF)
    ap.add_argument('--plays', default=None, help='local v2_plays.json instead of the published one')
    ap.add_argument('--check-auth', action='store_true', help='same as the check command')
    ap.add_argument('--port', type=int, default=8766)
    ap.add_argument('--origin', action='append', default=[], help='extra site allowed to read the local status')
    args = ap.parse_args(argv)
    if args.cmd == 'check' or args.check_auth:
        from . import account
        return account.check()
    if args.cmd == 'serve':
        from .server import serve
        serve(args.config, args.state, args.port, args.origin)
        return 0
    return report(args) if args.cmd == 'report' else run(args)
