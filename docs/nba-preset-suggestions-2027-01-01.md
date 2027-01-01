# NBA preset suggestions, 2027-01-01

**Update:** Jacob chose 1, 2 and 3. They start at 0-0 on 2027-01-02 as `ctx_un_am_l1`, `ra_a_pace` and `ra_bp_ast_l3`. Number 4 was not added.

Search on the fixed model (leak-free impact, `nba/docs/granular-impact.md`), stored lock prices, Oct 22 to Dec 31. 17,226 filters were scored on nights before a cut date only, then read on the nights after it. Three cut dates: Nov 25, Dec 10, Dec 17.

**Read this first.** Picking the best of 17,226 filters looks good by luck alone: on random outcomes the best search score reached 4.7, and the real best was 4.2 to 5.0. The 12 winners together returned -1.3%, +1.8% and +1.8% on the nights the search had not seen. So only the later-night column is evidence, and it is small. The shortlist below was also picked after seeing those later nights.

Records are won-lost, win rate, ROI at the stored price.

| Suggestion | Now: season | Suggested: season | Now: Dec 10 to 31 | Suggested: Dec 10 to 31 |
|---|---|---|---|---|
| 1. `ctx_am_l1`: Unders only | 216-132, 62.1%, +16.2% | 175-96, 64.6%, +21.0% | 93-67, 58.1%, +8.6% | 80-56, 58.8%, +9.9% |
| 2. `ra_un_am_pace`: grade A or better, both sides | 75-51, 59.5%, +8.3% | 54-17, 76.1%, +37.3% | 28-22, 56.0%, +1.4% | 17-7, 70.8%, +27.0% |
| 3. `ra_un_bp_ast`: both sides, Props Sim level 3+, -125 to +125 | 154-108, 58.8%, +8.8% | 83-47, 63.8%, +21.6% | 68-51, 57.1%, +6.0% | 35-23, 60.3%, +14.9% |
| 4. New: all markets, Under, A or better, Strong, pace top 10 | none | 116-60, 65.9%, +16.3% | none | 49-32, 60.5%, +7.9% |

1. The Overs in `ctx_am_l1` are 41-36 for -0.7% ROI: they add plays and no profit. Strongest case: it came out of the search at all three cut dates and made money after each.
2. Best numbers, fewest plays (71 all season, 24 since Dec 10).
3. Drops low-confidence plays and steep prices.
4. Overlaps the other Under presets, so it adds fewer new plays than its count suggests.

Priced with the impact term in the projection, as plays are from now on, the suggested versions are 149-82 (+21.1%), 59-24 (+28.2%), 95-61 (+16.3%) and 135-71 (+16.2%).

Rule from `docs/nba-7preset-prereg.md`: a changed preset is a new preset with a new start date. Each starts at 0-0.
