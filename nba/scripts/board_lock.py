#!/usr/bin/env python3
"""Freeze each game on the published Props board at the lock (Hybrid T-15 -> T-10: build_prop_signals.LOCK_MIN minutes before tip when both
starting fives are confirmed, else the first poll once both confirm up to a hard LOCK_FALLBACK_MIN floor; decided 2026-12-16).

The Track Record counts every prop as the board showed it at the lock (build_prop_signals.add_lock reads that same poll from the lean change log).
So the board must stop changing — props, players, outs, confirmed starters, game spread/total and feed freshness — at that same poll, or a user
can act on something the record never counts.

Called by snapshot.py right before board.json is pushed. Each poll:
  - every game before tip - LOCK_MIN: its board state is kept as that game's "pre" state, overwritten by every later poll up to tip - LOCK_MIN;
  - between tip - LOCK_MIN and tip - LOCK_FALLBACK_MIN: if both teams' starting fives were confirmed in pre, pre freezes right away; otherwise pre
    keeps updating until a poll confirms both fives (which freezes immediately) or tip - LOCK_FALLBACK_MIN passes (which freezes the last poll at
    or before tip - LOCK_FALLBACK_MIN);
  - from then on the published board carries that frozen state in place of the live one, plus board['locks'][game] = {t, at, late, src_ok}.
The leans and every other recorder keep reading the live board: only the published copy is frozen.
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_prop_signals import LOCK_MIN, LOCK_FALLBACK_MIN

STATE = 'board_lock.json'
KEEP_AFTER_TIP_S = 6 * 3600          # stop freezing a game on the board this long after tip (its props are off the board by then)
KEEP_STATE_S = 18 * 3600             # keep a game's lock in board_lock.json this long after tip: snapshot.py publishes the file as locks.json on nba-live,
                                     # where the Track Record lists the night's locked props until nba-daily (7:23 AM ET) settles the night


def _game_state(board, g):
    teams = {g.get('away'), g.get('home')}
    gid = str(g['id'])
    return {'t': board.get('t'),
            'game': g,                                              # the game as the board showed it (tip, spread, total): pricing and the grade read it
            'starters': {t: v for t, v in (board.get('starters') or {}).items() if t in teams},
            'src_ok': dict(board.get('src_ok') or {}),              # feed timestamps at the lock, so srcStale / sourceHold never age out before tip
            'props': [p for p in board.get('props') or [] if str(p.get('g')) == gid],
            'players': {pid: v for pid, v in (board.get('players') or {}).items() if isinstance(v, list) and len(v) > 1 and v[1] in teams},
            'outs': [o for o in board.get('outs') or [] if len(o) > 1 and o[1] in teams]}


def _both_fives(st, g):
    fives = (st or {}).get('starters') or {}
    away, home = g.get('away'), g.get('home')
    return bool(away and home and len(fives.get(away) or ()) == 5 and len(fives.get(home) or ()) == 5)


def _load(path):
    try:
        return json.load(open(path))
    except (OSError, ValueError):
        return {}


def _save(path, obj):
    with open(path + '.tmp', 'w') as f:
        json.dump(obj, f, separators=(',', ':'))
    os.replace(path + '.tmp', path)


def apply(root, board_path, now):
    """Freeze locked games in the board file at board_path in place. Returns {game id: lock entry} for games frozen on this poll's board."""
    try:
        board = json.load(open(board_path))
    except (OSError, ValueError):
        return {}
    now = board.get('t') or now        # the poll's own time: the same clock the lean log (and so the record's lock) uses
    pre_path = os.path.join(os.path.dirname(os.path.abspath(board_path)), 'nba_board_pre.json')
    pre, locked = _load(pre_path), _load(os.path.join(root, STATE))
    early_s, floor_s = LOCK_MIN * 60, LOCK_FALLBACK_MIN * 60
    frozen = {}
    for g in board.get('games') or []:
        gid, tip = str(g.get('id')), g.get('tip')
        if not tip:
            continue
        early, floor = tip - early_s, tip - floor_s
        if now <= early:
            pre[gid] = _game_state(board, g)
            continue
        if gid not in locked:
            p = pre.get(gid)
            if p and _both_fives(p, g):
                locked[gid] = {'tip': tip, 'teams': [g.get('away'), g.get('home')], 'at': early, 'late': False, **p}
            elif now <= floor:
                cur = _game_state(board, g)
                if _both_fives(cur, g):
                    locked[gid] = {'tip': tip, 'teams': [g.get('away'), g.get('home')], 'at': cur['t'] or now, 'late': False, **cur}
                else:
                    pre[gid] = cur
                    continue
            else:
                late = p is None
                locked[gid] = {'tip': tip, 'teams': [g.get('away'), g.get('home')], 'at': floor, 'late': late, **(p if p else _game_state(board, g))}
        if now < tip + KEEP_AFTER_TIP_S:
            frozen[gid] = locked[gid]
    if frozen:
        gids = set(frozen)
        teams = {t for L in frozen.values() for t in L['teams']}
        board['games'] = [frozen[str(g.get('id'))]['game'] if str(g.get('id')) in frozen and frozen[str(g.get('id'))].get('game') else g for g in board.get('games') or []]
        st = {t: v for t, v in (board.get('starters') or {}).items() if t not in teams}
        for L in frozen.values():
            st.update(L.get('starters') or {})
        board['starters'] = st
        board['props'] = [p for p in board.get('props') or [] if str(p.get('g')) not in gids] + [p for L in frozen.values() for p in L['props']]
        pl = {pid: v for pid, v in (board.get('players') or {}).items() if not (isinstance(v, list) and len(v) > 1 and v[1] in teams)}
        for L in frozen.values():
            pl.update(L['players'])
        board['players'] = pl
        board['outs'] = [o for o in board.get('outs') or [] if not (len(o) > 1 and o[1] in teams)] + [o for L in frozen.values() for o in L['outs']]
        board['locks'] = {gid: {'t': L['t'], 'at': L.get('at', L['tip'] - early_s), 'late': L['late'], 'src_ok': L.get('src_ok')} for gid, L in frozen.items()}
        board['lock_min'] = LOCK_MIN
        board['lock_fallback_min'] = LOCK_FALLBACK_MIN
        with open(board_path + '.tmp', 'w') as f:
            json.dump(board, f, separators=(',', ':'))
        os.replace(board_path + '.tmp', board_path)
    for gid in [k for k, L in locked.items() if now >= L['tip'] + KEEP_STATE_S]:
        locked.pop(gid, None)
    live = {str(g.get('id')) for g in board.get('games') or []}
    for gid in [k for k in pre if k not in live or k in locked]:
        pre.pop(gid, None)
    _save(pre_path, pre)
    _save(os.path.join(root, STATE), locked)
    return frozen
