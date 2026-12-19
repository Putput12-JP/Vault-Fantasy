"""Vault's NBA prop plays, read from the same ledger the Sharp Money page shows (sharp-data/v2_plays.json).

Only plays in the official NBA Plays set trade (play_set.py: the page's own heldBack and capOut, so a retired or held or capped-out row never does).
Triggers, each with its own switch and its own tag in the bot ledger:
  m6_edge   the 'nba-m6-edge' rule (docs/nba-m6-edge-prereg.md).
  preset7   the 'nba-7preset' rule (docs/nba-7preset-prereg.md), capped like the page (preset7.py).
Retired, never trade (RETIRED_TRIGGERS), whatever a config file says: rule_c (the untagged NBA prop gate play) and reb_a ('nba-reb-a'), both 2026-12-19.
Their config keys stay so an old config still loads. Retired and not wired: nba-aplus (2026-12-08), nba-ast-a and nba-sig5 (2026-12-10).
A prop that is in several rules is one play in the ledger (one row, `rule` is its first rule, `rules` lists them all), and the bot also keeps one order per
(player, market, line, side): if two open rows ever share that key, the higher-priority trigger (TRIGGER_ORDER) is the one that trades. A play is never staked twice.
"""
from . import preset7

RULE_TRIGGER = {'nba-m6-edge': 'm6_edge', 'nba-reb-a': 'reb_a', 'nba-7preset': 'preset7'}
TRIGGER_ORDER = ('m6_edge', 'preset7')     # who wins when one prop shows up under two triggers (M6 Edge first, then 7 Presets)
RETIRED_TRIGGERS = ('rule_c', 'reb_a')     # forward-only retirement 2026-12-19 (gates.js NBA_RULEC_RETIRED_SINCE): the config keys load, but these never trade


def trigger_of(play, cfg):
    """The trigger name this play qualifies under, or None."""
    if play.get('sport') != 'nba' or play.get('kind') != 'prop':
        return None
    if play.get('capOut') or play.get('rebCapOut') or play.get('m6CapOut') or play.get('p7CapOut'):   # logged, then passed over by a nightly lock: not a Play
        return None
    rule = play.get('rule')
    mkt = (play.get('prop') or {}).get('mkt')
    t = cfg['triggers']
    if rule is None:                                                 # an untagged gate play is Rule C: retired, not traded
        return None
    trg = RULE_TRIGGER.get(rule)
    if not trg or trg in RETIRED_TRIGGERS:                           # nba-reb-a (retired), nba-aplus, nba-ast-a, nba-sig5 and anything unknown: not traded
        return None
    tc = t.get(trg) or {}
    if not tc.get('enabled'):
        return None
    if tc.get('markets') and mkt not in tc['markets']:
        return None
    return trg


def _key(p):
    pr = p.get('prop') or {}
    return (pr.get('pid') or pr.get('name'), pr.get('mkt'), pr.get('line'), pr.get('side'))


def open_plays(doc, cfg, now, official=None):
    """Open plays that qualify, soonest first. Each is (play, trigger).
    official: the ids in the official Plays set (play_set.official_ids). None means unknown, and nothing qualifies."""
    if official is None:
        return []
    plays = [p for p in (doc.get('plays') or {}).values() if isinstance(p, dict) and p.get('id') in official]
    t = cfg['triggers'].get('preset7') or {}
    caps = cfg.get('preset7_caps') or {}
    p7 = [p for p in plays if p.get('rule') == 'nba-7preset' and p.get('status') != 'void']
    p7_ok = preset7.keep_ids(p7, caps.get('nightly_cap'), caps.get('max_per_player')) if p7 else set()    # the page's caps, mirrored; settled plays still hold their slots
    best = {}
    for p in plays:
        if p.get('status') != 'open':
            continue
        trg = trigger_of(p, cfg)
        if not trg or (trg == 'preset7' and p['id'] not in p7_ok):
            continue
        k = _key(p)
        if k not in best or TRIGGER_ORDER.index(trg) < TRIGGER_ORDER.index(best[k][1]):
            best[k] = (p, trg)
    out = sorted(best.values(), key=lambda x: x[0].get('start') or 0)
    return out
