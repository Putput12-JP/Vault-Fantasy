# Player-prop retro — week 16

<<<<<<< Updated upstream
_554 graded props (554 with a projection to score)._

## Headline

- **Record:** 280-274 (50.5%) vs 52.4% break-even → below break-even
- **CLV beat-rate:** 58.1% — how often we land on the right side of the closing line
- **Model vs market log-loss:** 0.7219 vs 0.6869 → **market prices probability better** by 0.0349
=======
_614 graded props (614 with a projection to score)._

## Headline

- **Record:** 310-304 (50.5%) vs 52.4% break-even → below break-even
- **CLV beat-rate:** 57.5% — how often we land on the right side of the closing line
- **Model vs market log-loss:** 0.7178 vs 0.6870 → **market prices probability better** by 0.0307
>>>>>>> Stashed changes

The closing line is the sharpest number the market posts, so it is our stand-in for "industry tools." Beating it on CLV = real side-selection edge; a worse log-loss = our confidence numbers are still less calibrated than consensus.

## By market

```
<<<<<<< Updated upstream
rec_yd         n= 139    72-67 51.8% | CLV 56.1% | MAE  18.2 bias +0.11 | edge -0.018
rec            n= 139    74-65 53.2% | CLV 62.6% | MAE   1.3 bias -0.33 | edge -0.028
rush_yd        n=  57    26-31 45.6% | CLV 52.6% | MAE  22.3 bias -6.70 | edge -0.120
rush_att       n=  57    27-30 47.4% | CLV 56.1% | MAE   4.0 bias -1.35 | edge -0.041
rush_rec_yd    n=  42    19-23 45.2% | CLV 47.6% | MAE  27.9 bias -12.66 | edge   -  
pass_td        n=  20     13-7 65.0% | CLV 60.0% | MAE   0.8 bias +0.28 | edge +0.009
pass_rush_yd   n=  20     8-12 40.0% | CLV 55.0% | MAE  69.2 bias +46.49 | edge   -  
pass_att       n=  20     13-7 65.0% | CLV 80.0% | MAE   6.5 bias +2.88 | edge +0.027
pass_cmp       n=  20    10-10 50.0% | CLV 70.0% | MAE   4.6 bias +1.55 | edge -0.022
pass_int       n=  20     9-11 45.0% | CLV 60.0% | MAE   0.9 bias +0.06 | edge   -  
pass_yd        n=  20     9-11 45.0% | CLV 50.0% | MAE  67.2 bias +38.30 | edge -0.025
=======
rec_yd         n= 155    83-72 53.5% | CLV 54.2% | MAE  17.5 bias +0.22 | edge -0.011
rec            n= 155    83-72 53.5% | CLV 60.6% | MAE   1.3 bias -0.30 | edge -0.023
rush_yd        n=  63    28-35 44.4% | CLV 50.8% | MAE  22.6 bias -5.60 | edge -0.112
rush_att       n=  63    29-34 46.0% | CLV 58.7% | MAE   3.9 bias -1.33 | edge -0.044
rush_rec_yd    n=  46    20-26 43.5% | CLV 52.2% | MAE  28.2 bias -10.51 | edge   -  
pass_td        n=  22     15-7 68.2% | CLV 59.1% | MAE   0.8 bias +0.32 | edge +0.013
pass_rush_yd   n=  22     9-13 40.9% | CLV 54.5% | MAE  69.7 bias +49.00 | edge   -  
pass_att       n=  22     14-8 63.6% | CLV 77.3% | MAE   6.1 bias +2.70 | edge +0.027
pass_cmp       n=  22    10-12 45.5% | CLV 72.7% | MAE   4.7 bias +1.91 | edge -0.022
pass_int       n=  22    10-12 45.5% | CLV 59.1% | MAE   1.0 bias -0.07 | edge   -  
pass_yd        n=  22     9-13 40.9% | CLV 50.0% | MAE  67.7 bias +41.39 | edge -0.030
>>>>>>> Stashed changes
```

## By position

```
<<<<<<< Updated upstream
RB     n= 198   101-97 51.0% | CLV 54.5% | MAE  14.2 bias -6.26 | edge -0.068
QB     n= 152    76-76 50.0% | CLV 59.9% | MAE  21.3 bias +12.52 | edge -0.017
WR     n= 134    63-71 47.0% | CLV 63.4% | MAE  13.5 bias +0.01 | edge -0.031
TE     n=  70    40-30 57.1% | CLV 54.3% | MAE   7.4 bias +1.50 | edge +0.006
=======
RB     n= 218  106-112 48.6% | CLV 56.9% | MAE  14.3 bias -5.25 | edge -0.071
QB     n= 168    84-84 50.0% | CLV 58.9% | MAE  21.2 bias +13.16 | edge -0.008
WR     n= 152    76-76 50.0% | CLV 59.9% | MAE  12.7 bias -0.23 | edge -0.028
TE     n=  76    44-32 57.9% | CLV 51.3% | MAE   7.6 bias +1.71 | edge +0.020
>>>>>>> Stashed changes
```

## Over vs under

```
<<<<<<< Updated upstream
over   n= 319  158-161 49.5% | CLV 52.4% | MAE  17.2 bias +7.57 | edge -0.020
under  n= 235  122-113 51.9% | CLV 66.0% | MAE  12.2 bias -7.00 | edge -0.055
=======
over   n= 356  174-182 48.9% | CLV 52.5% | MAE  16.9 bias +7.62 | edge -0.017
under  n= 258  136-122 52.7% | CLV 64.3% | MAE  12.3 bias -6.01 | edge -0.049
>>>>>>> Stashed changes
```

## Calibration (model P(over) → realized)

```
      bucket    n   pred  actual
<<<<<<< Updated upstream
0.50-0.55    155  0.526   0.542
0.55-0.60     99  0.573   0.566
0.60-0.65     92  0.621   0.467  << overconfident
0.65-0.70     35  0.673   0.486  << overconfident
0.70-0.80     20  0.733   0.350  << overconfident
=======
0.50-0.55    168  0.526   0.524
0.55-0.60    115  0.573   0.574
0.60-0.65    103  0.622   0.466  << overconfident
0.65-0.70     36  0.673   0.500  << overconfident
0.70-0.80     22  0.732   0.409  << overconfident
>>>>>>> Stashed changes
```

## Best category

Ranked by demonstrated edge (sample-shrunk log-loss + CLV, collapsed when the two disagree), so a lucky small-sample market can't top it.

<<<<<<< Updated upstream
- **Best market: pass_att** — 13-7 (65.0%), CLV 80.0%, log-loss edge +0.027, projection MAE 6.5.
- **Best position: TE** — 40-30 (57.1%), CLV 54.3%, log-loss edge +0.006, projection MAE 7.4.

## Flags

- **[vs-market]** rush_yd: market prices it better (log-loss +0.120 worse) — defer / blend toward the line
- **[vs-market]** rush_att: market prices it better (log-loss +0.041 worse) — defer / blend toward the line
- **[bias]** rush_rec_yd: UNDER-projects by 12.7 (42 props, MAE 27.9) — systematic, not noise
- **[bias]** pass_td: OVER-projects by 0.3 (20 props, MAE 0.8) — systematic, not noise
- **[bias]** pass_rush_yd: OVER-projects by 46.5 (20 props, MAE 69.2) — systematic, not noise
- **[bias]** pass_att: OVER-projects by 2.9 (20 props, MAE 6.5) — systematic, not noise
- **[bias]** pass_yd: OVER-projects by 38.3 (20 props, MAE 67.2) — systematic, not noise
=======
- **Best market: pass_att** — 14-8 (63.6%), CLV 77.3%, log-loss edge +0.027, projection MAE 6.1.
- **Best position: TE** — 44-32 (57.9%), CLV 51.3%, log-loss edge +0.020, projection MAE 7.6.

## Flags

- **[vs-market]** rush_yd: market prices it better (log-loss +0.112 worse) — defer / blend toward the line
- **[vs-market]** rush_att: market prices it better (log-loss +0.044 worse) — defer / blend toward the line
- **[bias]** rush_rec_yd: UNDER-projects by 10.5 (46 props, MAE 28.2) — systematic, not noise
- **[bias]** pass_td: OVER-projects by 0.3 (22 props, MAE 0.8) — systematic, not noise
- **[bias]** pass_rush_yd: OVER-projects by 49.0 (22 props, MAE 69.7) — systematic, not noise
- **[bias]** pass_att: OVER-projects by 2.7 (22 props, MAE 6.1) — systematic, not noise
- **[bias]** pass_cmp: OVER-projects by 1.9 (22 props, MAE 4.7) — systematic, not noise
- **[bias]** pass_yd: OVER-projects by 41.4 (22 props, MAE 67.7) — systematic, not noise
- **[vs-market]** pass_yd: market prices it better (log-loss +0.030 worse) — defer / blend toward the line
>>>>>>> Stashed changes
- **[grades]** grade ladder is non-monotonic vs win% — the letter grade is not separating winners from losers this slice

---
_Auto-generated by `scripts/weekly_prop_retro.py` off the settlement tape; refreshes with each settle. See git history for dates._
