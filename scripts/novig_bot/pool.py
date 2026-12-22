"""Which plays the recorder's bot buys: either rule, best Novig price first (owner's decision, Dec 22 2026).

The lock's tracker writes every prop that qualifies under M6 Edge or 7 Presets, before the page's nightly cap cuts any (track-v2-plays.mjs novigPool),
each with one fair price: 0.75 market / 0.25 model, the same blend for both rules. This module freezes that list per game at the game's first poll inside
T-15, and the engine prices the frozen plays on Novig, then buys in tip order, the biggest (fair - price - fee) first:
    NIGHT_MAX a night, GAME_MAX a game, one play per player, never above fair.
That is the setup tested on stored Novig prices from Oct 30 to Dec 21 2026 (75-43, +18.0% ROI after fees, 95% range -5% to +39%: not proven). The page's own
Plays list still fills M6 Edge first, so the two lists can differ. novig/qualifiers.jsonl keeps every frozen list, bought or not."""
import json
import os

from scripts.polymarket_bot.config import SHARED_CAP
from scripts.polymarket_bot.engine import night_of
from scripts.polymarket_bot.feed import RULE_TRIGGER
from scripts.polymarket_bot.match import norm_name

NIGHT_MAX = SHARED_CAP     # gates.js SHARED_CAP
GAME_MAX = 2               # gates.js SHARED_PER_GAME
FILE = os.path.join('novig', 'qualifiers.jsonl')


def _lines(path):
    out = []
    if os.path.isfile(path):
        with open(path) as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:                       # a torn last line
                    pass
    return out


def freeze(path, pool, now):
    """Add this poll's new games to the file, and return the frozen plays of games that have not tipped. A game already in the file keeps its first list."""
    have = {(g['game'], night_of(g['start'])): g for g in _lines(path)}
    new = []
    for gid, g in ((pool or {}).get('games') or {}).items():
        k = (gid, night_of(g['start']))
        if k not in have:
            have[k] = {'game': gid, 'start': g['start'], 't': int(pool['t']), 'plays': g['plays']}
            new.append(have[k])
    if new:
        os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
        torn = os.path.isfile(path) and os.path.getsize(path) > 0 and open(path, 'rb').read()[-1:] != b'\n'
        with open(path, 'a') as f:
            f.write('\n' if torn else '')
            for g in new:
                f.write(json.dumps(g, separators=(',', ':')) + '\n')
    return [p for g in have.values() if g['start'] > now for p in g['plays']]


def plays(rows, cfg):
    """[(play, trigger)] for the triggers that are on."""
    out = []
    for p in rows:
        trg = RULE_TRIGGER.get(p.get('rule'))
        if trg in ('m6_edge', 'preset7') and (cfg['triggers'].get(trg) or {}).get('enabled'):
            out.append((p, trg))
    return out


def full(led, mode, play, event_id):
    """Why this play has no slot left, or None. A bet holds its slot once it is filled, or sent with no answer yet; a refused order does not."""
    night, name, gid = night_of(play['start']), norm_name(play['prop']['name']), play['prop'].get('gid')
    held = [r for r in led['rows'].values() if r.get('mode') == mode and r.get('start') and night_of(r['start']) == night
            and (mode == 'dry' or r.get('filled') or r.get('unconfirmed'))]
    if any(norm_name(r['name']) == name for r in held):
        return 'already bought another prop on this player tonight'
    if sum(1 for r in held if (gid and r.get('gid') == gid) or (event_id and r.get('event_id') == event_id)) >= GAME_MAX:
        return '%d better-priced plays already bought in this game' % GAME_MAX
    if len(held) >= NIGHT_MAX:
        return 'already at %d plays tonight' % NIGHT_MAX
    return None
