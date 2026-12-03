"""Vault's NBA prop plays, read from the same ledger the Sharp Money page shows (sharp-data/v2_plays.json).

Triggers, each with its own switch and its own tag in the bot ledger:
  rule_c  an untagged NBA prop Play first seen on or after the Nov 3 2026 6 PM CT go-live of rule C
          (gates.js NBA_FAIR_SINCE), and not stamped capOut by the nightly top-5 lock (those are not Plays).
  aplus   the 'nba-aplus' rule, only for the stats listed in config (pts, pra by default).
  ast_a   the 'nba-ast-a' rule (Assists A- over, registered 2026-12-03, docs/nba-ast-a-prereg.md), assists markets only.
The 5/5 signal rule ('nba-sig5') is not wired: 3-4 on 7 settled plays is too few to trade.
"""
RULE_C_SINCE = 1793750400   # Nov 3 2026 6:00 PM Central, gates.js NBA_FAIR_SINCE


def trigger_of(play, cfg):
    """The trigger name this play qualifies under, or None."""
    if play.get('sport') != 'nba' or play.get('kind') != 'prop':
        return None
    if play.get('capOut'):                       # logged, then passed over by the nightly top-5 lock: not a Play
        return None
    rule = play.get('rule')
    mkt = (play.get('prop') or {}).get('mkt')
    t = cfg['triggers']
    if rule == 'nba-aplus':
        a = t.get('aplus') or {}
        return 'aplus' if a.get('enabled') and mkt in (a.get('markets') or []) else None
    if rule == 'nba-ast-a':
        return 'ast_a' if (t.get('ast_a') or {}).get('enabled') and mkt == 'ast' else None
    rc = t.get('rule_c') or {}
    if rule is None and rc.get('enabled') and mkt in (rc.get('markets') or ['pts', 'pra']) and (play.get('firstSeen') or 0) >= RULE_C_SINCE:
        return 'rule_c'
    return None


def open_plays(doc, cfg, now):
    """Open plays that qualify, soonest first. Each is (play, trigger)."""
    out = []
    for p in (doc.get('plays') or {}).values():
        if not isinstance(p, dict) or p.get('status') != 'open':
            continue
        trg = trigger_of(p, cfg)
        if trg:
            out.append((p, trg))
    out.sort(key=lambda x: x[0].get('start') or 0)
    return out
