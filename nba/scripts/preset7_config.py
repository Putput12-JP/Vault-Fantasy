"""nba-7preset volume controls, the Python copy. Dependency-free on purpose: prop_rules.py and the Polymarket bot both read it, and
sharp-money/v2/gates.js (GATES.PRESET7_NIGHTLY_CAP / GATES.PRESET7_MAX_PER_PLAYER) holds the JS copy. tests/test_nba_7preset.py fails if the two differ.

PRESET7_NIGHTLY_CAP         most nba-7preset plays logged in one night (ET date of the tip). None = no limit.
PRESET7_MAX_PER_PLAYER      most nba-7preset plays on one player in one night, across stats and sides. None = no limit.
Both are PENDING (Jacob picks them from a parallel backtest, 2026-12-18), so both ship uncapped. Change them here and in gates.js, nowhere else.

The ranking that fills the cap (the same in gates.js capP7 / capOut and in the bot's mirror, PRESET7_RANK):
  1. presets matched, most first (Multi before single)
  2. Grade v2 points on the play's side, most first (A+ 7, A 6, A- 5, B+ 4 ...)
  3. blended edge at the stored sportsbook price, most first (no stored edge ranks last)
  4. better (lower) implied price, then the play id, so the order is total
Within a night, slots fill as each game locks (T-15 before that game's tip, earlier tips first); inside one lock group the ranking above decides.
"""
PRESET7_NIGHTLY_CAP = None
PRESET7_MAX_PER_PLAYER = None
PRESET7_RANK = ('preset_count', 'grade_points', 'blended_edge', 'price', 'id')


def rank_key(preset_count, grade_points, edge, price_p, play_id):
    """Sort key (ascending = best first) for the ranking above."""
    return (-(preset_count or 0), -(grade_points or 0), -(edge if edge is not None else -9.0), price_p if price_p is not None else 9.0, str(play_id))


def apply_caps(items, nightly_cap=PRESET7_NIGHTLY_CAP, per_player=PRESET7_MAX_PER_PLAYER):
    """items: dicts with night, pid, start, rank (rank_key tuple). Returns the ids kept, filling a night's slots lock group by lock group (earlier tip first), then by rank."""
    kept, by = [], {}
    for it in items:
        by.setdefault(it['night'], []).append(it)
    for rows in by.values():
        if per_player is not None:                    # best-ranked plays per player first (as nba-m6-edge does), then the slots
            n, ok = {}, []
            for it in sorted(rows, key=lambda x: (x['rank'], x['start'])):
                if n.get(it['pid'], 0) < per_player:
                    n[it['pid']] = n.get(it['pid'], 0) + 1
                    ok.append(it)
            rows = ok
        slots = nightly_cap
        for it in sorted(rows, key=lambda x: (x['start'], x['rank'])):
            if slots is not None and slots <= 0:
                break
            if slots is not None:
                slots -= 1
            kept.append(it['id'])
    return kept
