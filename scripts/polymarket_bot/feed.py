"""Vault's NBA prop plays, read from the same ledger the Sharp Money page shows (sharp-data/v2_plays.json).

Only plays in the official NBA Plays set trade (play_set.py: the page's own heldBack and capOut, so a retired or held or capped-out row never does).
Triggers, each with its own switch and its own tag in the bot ledger:
  rule_c    an untagged NBA prop Play first seen on or after the Nov 3 2026 6 PM CT go-live of rule C (gates.js NBA_FAIR_SINCE). Its markets are configurable.
  m6_edge   the 'nba-m6-edge' rule (docs/nba-m6-edge-prereg.md).
  reb_a     the 'nba-reb-a' rule.
  preset7   the 'nba-7preset' rule (docs/nba-7preset-prereg.md), capped like the page (preset7.py).
Retired and not wired: nba-aplus (2026-12-08), nba-ast-a and nba-sig5 (2026-12-10).
A prop that is in several rules is one play in the ledger (one row, `rule` is its first rule, `rules` lists them all), and the bot also keeps one order per
(player, market, line, side): if two open rows ever share that key, the higher-priority trigger (TRIGGER_ORDER) is the one that trades. A play is never staked twice.
"""
from . import preset7

RULE_C_SINCE = 1793750400   # Nov 3 2026 6:00 PM Central, gates.js NBA_FAIR_SINCE
RULE_TRIGGER = {'nba-m6-edge': 'm6_edge', 'nba-reb-a': 'reb_a', 'nba-7preset': 'preset7'}
TRIGGER_ORDER = ('rule_c', 'm6_edge', 'reb_a', 'preset7')     # who wins when one prop shows up under two triggers (the older, better-tested rule)


def trigger_of(play, cfg):
    """The trigger name this play qualifies under, or None."""
    if play.get('sport') != 'nba' or play.get('kind') != 'prop':
        return None
    if play.get('capOut') or play.get('rebCapOut') or play.get('m6CapOut') or play.get('p7CapOut'):   # logged, then passed over by a nightly lock: not a Play
        return None
    rule = play.get('rule')
    mkt = (play.get('prop') or {}).get('mkt')
    t = cfg['triggers']
    if rule is None:
        rc = t.get('rule_c') or {}
        if rc.get('enabled') and mkt in (rc.get('markets') or ['pts', 'pra']) and (play.get('firstSeen') or 0) >= RULE_C_SINCE:
            return 'rule_c'
        return None
    trg = RULE_TRIGGER.get(rule)
    if not trg:                                                      # nba-aplus, nba-ast-a, nba-sig5 and anything unknown: not traded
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
