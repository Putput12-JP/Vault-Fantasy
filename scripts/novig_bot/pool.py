"""Which plays the recorder's bot buys: either rule, best Novig price first (owner's decision, Dec 22 2026).

The lock's tracker writes every prop that qualifies under M6 Edge or 7 Presets, before the page's nightly cap cuts any (track-v2-plays.mjs novigPool),
each with one fair price: 0.75 market / 0.25 model, the same blend for both rules. This module freezes that list per game at the game's first poll inside
T-15, and the engine prices the frozen plays on Novig, then buys in tip order, the biggest (fair - price - fee) first:
    NIGHT_MAX a night, GAME_MAX a game, one play per player, never more than config fair_buffer above fair (1 point since Dec 22 2026; before that, never above fair).
The setup with no buffer was tested on stored Novig prices from Oct 30 to Dec 21 2026 (75-43, +18.0% ROI after fees, 95% range -5% to +39%: not proven). The picks
are the page's Plays (at_lock.pick), and the live bot buys from them. novig/qualifiers.jsonl keeps every frozen list, picked or not."""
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


def restore(path, ledger_dir, now, days=3):
    """Put back frozen plays that are in none of the three ledgers, as Passed rows, so they are graded. The long Sharp Money job can publish an older copy of
    the Passed ledger over the row the lock just wrote; Plays rows have the lock log for that, Passed rows had nothing. Returns how many it put back."""
    rows = [p for g in _lines(path) if now - days * 86400 < g['start'] for p in g['plays']]
    if not rows:
        return 0
    seen, dst, led = set(), os.path.join(ledger_dir, 'v2_passed.json'), {'v': 1, 'plays': {}}
    for f in ('v2_plays.json', 'v2_watch.json', 'v2_passed.json'):
        fp = os.path.join(ledger_dir, f)
        if os.path.isfile(fp):
            with open(fp) as fh:
                d = json.load(fh)
            seen |= set(d.get('plays') or {}) | set(d.get('merged') or {})
            if f == 'v2_passed.json':
                led = d
    lost = [p for p in rows if p['id'] not in seen]
    if lost:
        for p in lost:
            led.setdefault('plays', {})[p['id']] = p
        with open(dst + '.tmp', 'w') as fh:
            json.dump(led, fh, separators=(',', ':'))
        os.replace(dst + '.tmp', dst)
    return len(lost)


EXTRA_TRIGGERS = {('nfl', 'prop'): 'nfl_prop', ('cbb', 'book'): 'cbb_book', ('nba', 'book'): 'nba_book', ('cfb', 'book'): 'cfb_book'}


def trigger_of(p):
    """Trigger name for a play dict: NBA prop rule trigger or multi-sport (sport, kind) trigger."""
    trg = RULE_TRIGGER.get(p.get('rule'))
    if trg in ('m6_edge', 'preset7'):
        return trg
    return EXTRA_TRIGGERS.get((p.get('sport'), p.get('kind')))


def extra_plays(doc, cfg, now):
    """Open multi-sport plays (NFL props, CBB/NBA game lines) from v2_plays.json whose triggers are enabled."""
    out = []
    for p in ((doc or {}).get('plays') or {}).values():
        if not isinstance(p, dict) or p.get('status') != 'open' or (p.get('start') or 0) <= now:
            continue
        trg = EXTRA_TRIGGERS.get((p.get('sport'), p.get('kind')))
        tc = (cfg.get('triggers') or {}).get(trg) or {}
        if trg and tc.get('enabled'):
            out.append(p)
    return out


def plays(rows, cfg):
    """[(play, trigger)] for the triggers that are on."""
    out = []
    for p in rows:
        trg = trigger_of(p)
        tc = (cfg.get('triggers') or {}).get(trg) or {}
        if not (trg and tc.get('enabled')):
            continue
        mkt = (p.get('prop') or {}).get('mkt') if p.get('prop') else (p.get('game') or {}).get('m')
        if not tc.get('markets') or mkt in tc['markets']:
            out.append((p, trg))
    return out


def full(led, mode, play, event_id):
    """Why this play has no slot left, or None. A bet holds its slot once it is filled, or sent with no answer yet; a refused order does not."""
    night = night_of(play['start'])
    pr = play.get('prop') or {}
    name = norm_name(pr['name']) if pr.get('name') else None
    gid = pr.get('gid') or (play.get('game') or {}).get('gk')
    held = [r for r in led['rows'].values() if r.get('mode') == mode and r.get('start') and night_of(r['start']) == night
            and (mode == 'dry' or r.get('filled') or r.get('unconfirmed'))]
    if name and any(r.get('kind') != 'book' and norm_name(r.get('name', '')) == name for r in held):
        return 'already bought another prop on this player tonight'
    if sum(1 for r in held if (gid and r.get('gid') == gid) or (event_id and r.get('event_id') == event_id)) >= GAME_MAX:
        return '%d plays already bought in this game' % GAME_MAX
    if len(held) >= NIGHT_MAX:
        return 'already at %d plays tonight' % NIGHT_MAX
    return None
