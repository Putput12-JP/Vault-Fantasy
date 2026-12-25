# Model scoreboard: Vault vs. the market

_Week 1 of the model-upgrade plan. Every number compares Vault's probability with the market's no-vig probability for the SAME bet (same line, same result). Log-loss: lower is better. **Skill** = 1 − Vault/market log-loss: above 0 means Vault knew something the market didn't. No-vig = power method._

## Props

```
market        at the CLOSE                                        at the OPEN                                         verdict (close)
all           n=9232  LL 0.7022 vs 0.6857  skill -0.024 z -7.6    n=8511  LL 0.6992 vs 0.6859  skill -0.019 z -5.9    market better than Vault
pass_att      n= 356  LL 0.7052 vs 0.6902  skill -0.022 z -1.6    n= 360  LL 0.7054 vs 0.6951  skill -0.015 z -1.0    level with the market (within noise)
pass_cmp      n= 374  LL 0.7044 vs 0.6906  skill -0.020 z -1.6    n= 370  LL 0.7000 vs 0.6875  skill -0.018 z -1.3    level with the market (within noise)
pass_td       n= 408  LL 0.6728 vs 0.6741  skill +0.002 z +0.2    n= 420  LL 0.6791 vs 0.6787  skill -0.001 z -0.1    level with the market (within noise)
pass_yd       n= 389  LL 0.7152 vs 0.6915  skill -0.034 z -2.4    n= 383  LL 0.7157 vs 0.6922  skill -0.034 z -2.3    market better than Vault
rec           n=2674  LL 0.6901 vs 0.6725  skill -0.026 z -4.5    n=2776  LL 0.6896 vs 0.6759  skill -0.020 z -3.6    market better than Vault
rec_yd        n=2803  LL 0.7019 vs 0.6916  skill -0.015 z -2.8    n=2181  LL 0.7001 vs 0.6910  skill -0.013 z -2.3    market better than Vault
rush_att      n=1125  LL 0.7055 vs 0.6935  skill -0.017 z -1.9    n=1098  LL 0.6947 vs 0.6909  skill -0.005 z -0.6    level with the market (within noise)
rush_yd       n=1103  LL 0.7333 vs 0.6938  skill -0.057 z -4.6    n= 923  LL 0.7309 vs 0.6947  skill -0.052 z -3.9    market better than Vault
```

### 0.5 lines: market vs. result (capture watch)

_0.5 lines were excluded until the price capture was fixed; this checks they stay clean. |z| of 3+ means the banked prices are coming from another line again._

```
market            n  market P(over)  over rate      z
all            1072             51%        56%   +3.0
pass_int        434             50%        52%   +1.2
pass_td          72             62%        60%   -0.5
rec             404             55%        62%   +2.9
rec_yd          120             40%        48%   +1.9
rush_att          5             63%        80%   +0.8
rush_yd          37             46%        43%   -0.3
```

### Props: line value and units on Vault's side

```
market         beat close  avg CLV    open: win   units    close: win   units
all                   58%   +0.1pp        53%   -204.8u         52%   -310.4u
pass_att              65%   +0.3pp        54%    +12.9u         53%     +4.2u
pass_cmp              58%   +0.1pp        47%    -43.5u         47%    -39.6u
pass_td               49%   -0.0pp        56%    -26.1u         55%    -22.5u
pass_yd               53%   +0.1pp        50%    -23.7u         50%    -22.0u
rec                   58%   +0.2pp        56%    +16.8u         54%    -11.6u
rec_yd                56%   -0.0pp        52%    -58.0u         52%    -55.2u
rush_att              60%   +0.4pp        52%    -10.0u         50%    -42.7u
rush_yd               59%   +0.1pp        49%    -64.7u         48%    -95.4u
```

## Game markets (at the close)

```
games   n= 625  LL 0.6949 vs 0.6712  skill -0.035 z -3.6    market better than Vault                 beat close   31%  units  -50.2u
ml      n= 187  LL 0.6311 vs 0.6197  skill -0.018 z -1.0    level with the market (within noise)     beat close   47%  units   -5.5u
spread  n= 216  LL 0.7220 vs 0.6939  skill -0.041 z -2.8    market better than Vault                 beat close   27%  units  -28.9u
total   n= 222  LL 0.7224 vs 0.6926  skill -0.043 z -2.4    market better than Vault                 beat close   22%  units  -15.8u
```

## News triggers (plan Week 3)

_Does fresh role news beat what the market already priced? Pre-game info only: a usage or snap-share jump or drop in the player's last game, or his position's top teammate not playing. **Go** only if Vault's big disagreements that agree with the news beat the ones without news._

```
trigger                   OPEN: over hit vs market said     CLOSE: over hit vs market said
mixed                     n= 451  49.0% vs  49.0%           n= 501  50.3% vs  49.1%
no news                   n=3524  48.8% vs  49.3%           n=3819  49.4% vs  49.4%
usage down                n=1241  47.8% vs  49.4%           n=1405  48.8% vs  49.2%
usage up / teammate out   n=4815  49.8% vs  49.6%           n=5136  49.7% vs  49.6%

Vault vs market disagreements of 8+ pts (close):
  against the news         n=1369  Vault's side won 682-687  skill -0.064 z -5.1
  agrees with the news     n= 823  Vault's side won 432-391  skill -0.028 z -1.8
  no news                  n=1257  Vault's side won 631-626  skill -0.046 z -3.5
```

## Sharp-book lead: does Pinnacle move first?

_When Pinnacle's no-vig line sat half a point or more off the recreational books 3+ hours out, did those books move toward it by kickoff? FanDuel is the control: an off-the-pack book gets pulled back toward the pack whoever it is, so Pinnacle only counts as sharp if it clearly beats FanDuel. Weeks 1-3 are replayed from the saved odds feed; later weeks are logged live._

```
spread  Pinnacle    n= 89  toward  55 / away  21  avg move toward +0.36 pts ±0.10
spread  FanDuel     n=128  toward  70 / away  45  avg move toward +0.01 pts ±0.14
        -> GO: Pinnacle leads the market
total   Pinnacle    n= 46  toward  27 / away  16  avg move toward +0.21 pts ±0.15
total   FanDuel     n=105  toward  66 / away  31  avg move toward +0.43 pts ±0.18
        -> too few games (46 of 50)
props   Pinnacle    n=493  toward 267 / away  41  net share toward +0.46 ±0.04
props   FanDuel     n=147  toward  74 / away  16  net share toward +0.40 ±0.08
props   DraftKings  n= 58  toward  21 / away  10  net share toward +0.19 ±0.13
        -> NO-GO: not ahead of the controls (+0.06, z +0.7)
```

## Signals: Kalshi, Polymarket sharp accounts, withheld props

_Logged live before kickoff, graded here. Context only until a row says GO (50+ bets and the side winning 2+ standard errors more often than its price said)._

```
Kalshi vs books (5+ pts apart)     n= 75  side won  45, price said   37.2  -> no edge yet (z +1.8)
  all Kalshi-priced lines: n=2848  log-loss Kalshi 0.6806  books 0.6817
Vault vs Kalshi (10+ pts, Kalshi)  n=185  side won  86, price said   99.4  -> no edge yet (z -2.0)
PM sharp $25k+ (all)               n= 39  side won  25, price said   18.6  -> tracking (39 of 50)
PM sharp vs crowd disagree         n=  9  side won   5, price said    3.6  -> tracking (9 of 50)
PM sharp with crowd                n= 18  side won  13, price said    9.6  -> tracking (18 of 50)
Withheld props (teammate out)      lines=1756  model lean won 916  overs hit 877  | would-be plays 13-17 -4.3u
```

## Anchored shadow: live grades vs market-anchored grades (Week 4 retro)

_The anchored grade starts from the no-vig opening price and moves toward Vault only as far as Vault's measured skill in that market (weights fit on earlier weeks only, so every row is out of sample). Shadow only: the board still shows live grades. Switch only if the anchored A/B beat the live A/B on fresh weeks and its log-loss stays below the market's._

```
week    rows    live A/B: open           close   anchored A/B: open           close
Wk 2     516      84-64 +15.2u    83-65 +13.0u                 –               –
Wk 3     490       66-59 +8.4u     61-64 -0.7u       22-18 +6.5u     23-17 +7.1u
Wk 4     635       72-65 +9.0u     71-66 +3.8u       10-10 +0.7u     10-10 +0.8u
Wk 5     566       57-57 -1.6u     56-58 -7.0u        14-8 +5.2u      14-8 +4.2u
Wk 6     547       44-55 -9.8u     47-52 -7.0u         6-6 +0.7u       6-6 +1.2u
Wk 7     541       40-40 +1.4u     41-39 +1.6u         3-6 -2.5u       3-6 -2.4u
Wk 8     550       38-45 -5.1u     39-44 -6.1u         4-8 -3.9u       4-8 -4.0u
Wk 9     554       56-46 +7.3u     58-44 +8.9u         5-2 +2.7u       5-2 +2.0u
Wk 10    564      63-45 +19.7u    62-46 +11.9u         0-2 -2.0u       0-2 -2.0u
Wk 11    553       58-66 -6.8u    56-68 -11.5u         6-5 -0.3u       5-6 -2.0u
Wk 12    639      79-59 +18.8u    80-58 +18.0u         4-3 +0.5u       4-3 +0.1u
Wk 13    542       61-55 +5.2u     65-51 +9.7u         2-9 -7.0u       2-9 -7.3u
Wk 14    627      64-90 -28.8u    67-87 -23.9u         5-5 -0.0u       5-5 -0.6u
Wk 15    681       72-85 -9.4u    74-83 -11.7u         3-5 +0.7u       3-5 +0.3u
Wk 16     34         3-6 -2.8u       4-5 -1.3u         1-0 +1.4u       1-0 +1.2u
all     8039    857-837 +20.6u   864-830 -2.4u       85-87 +2.9u     85-87 -1.4u
log-loss at the open, same 8039 props: market 0.6855  live model 0.6979  anchored 0.6851
```

## Timing: Best Bets by how early they posted (plan Weeks 3-4)

_Every Best Bets play (the locked card plus the background log), graded at the line and price it posted with, then re-priced at the close. If posting early is where the value is, the gap between the two should be widest in the earliest rows._

```
posted                 record  units posted  units at close  beat close
3+ days before          24-16         +7.5u           +6.0u       18/37
1-3 days before         27-18        +11.0u          +10.3u       13/44
6-24 hours before       20-22         -1.7u           -2.9u       15/40
under 6 hours           34-17        +14.9u          +10.9u       13/44
```

- Spread/total market = no-vig closing price at the number where banked (from Sep 28), else 50/50; Vault's cover chance uses its line and the fitted sd. ML = no-vig closing moneyline.

## By week (props at the close / games at the close)

```
Wk  1  props n= 514  LL 0.7137 vs 0.6891  skill -0.036 z -2.3     games n=  40  LL 0.7254 vs 0.6807  skill -0.066 z -1.6
Wk  2  props n= 553  LL 0.6919 vs 0.6826  skill -0.014 z -0.8     games n=  44  LL 0.7196 vs 0.6851  skill -0.051 z -1.2
Wk  3  props n= 590  LL 0.6974 vs 0.6883  skill -0.013 z -0.9     games n=  43  LL 0.6656 vs 0.6847  skill +0.028 z +0.7
Wk  4  props n= 676  LL 0.7079 vs 0.6950  skill -0.019 z -1.8     games n=  44  LL 0.7003 vs 0.6903  skill -0.015 z -0.4
Wk  5  props n= 597  LL 0.6944 vs 0.6794  skill -0.022 z -1.9     games n=  42  LL 0.6743 vs 0.6863  skill +0.017 z +0.6
Wk  6  props n= 585  LL 0.7006 vs 0.6834  skill -0.025 z -2.0     games n=  37  LL 0.7679 vs 0.7216  skill -0.064 z -2.3
Wk  7  props n= 587  LL 0.6877 vs 0.6835  skill -0.006 z -0.5     games n=  41  LL 0.7071 vs 0.6723  skill -0.052 z -1.2
Wk  8  props n= 608  LL 0.7138 vs 0.6850  skill -0.042 z -3.4     games n=  38  LL 0.6595 vs 0.6433  skill -0.025 z -0.9
Wk  9  props n= 624  LL 0.6999 vs 0.6856  skill -0.021 z -1.9     games n=  42  LL 0.6491 vs 0.6208  skill -0.046 z -1.5
Wk 10  props n= 622  LL 0.7036 vs 0.6937  skill -0.014 z -1.3     games n=  41  LL 0.6283 vs 0.6524  skill +0.037 z +1.0
Wk 11  props n= 582  LL 0.7047 vs 0.6860  skill -0.027 z -2.5     games n=  35  LL 0.7098 vs 0.6423  skill -0.105 z -2.4
Wk 12  props n= 670  LL 0.6882 vs 0.6823  skill -0.009 z -0.8     games n=  45  LL 0.7163 vs 0.6559  skill -0.092 z -2.0
Wk 13  props n= 596  LL 0.7144 vs 0.6942  skill -0.029 z -2.5     games n=  39  LL 0.7492 vs 0.7035  skill -0.065 z -1.5
Wk 14  props n= 678  LL 0.7073 vs 0.6752  skill -0.048 z -4.0     games n=  45  LL 0.6465 vs 0.6353  skill -0.018 z -0.7
Wk 15  props n= 710  LL 0.7047 vs 0.6837  skill -0.031 z -2.7     games n=  46  LL 0.7155 vs 0.7008  skill -0.021 z -0.7
Wk 16  props n=  40  LL 0.7367 vs 0.6743  skill -0.093 z -1.6     games n=   3  LL 0.6985 vs 0.5728  skill -0.219 z -1.7
```

## How to read this

- A model change ships only if it moves **skill** up on the markets it touches, over enough bets. **z** is the log-loss gap divided by its standard error on the same bets: 2 or more (either way) is a real difference, under 2 is noise. Below 30 bets the verdict says too few.
- CLV is the fast signal for game lines. For props it is weak (low limits let one bet push the line), so props lean on skill, calibration and units by market and side.
- Open vs. close units show what betting when Vault grades is worth versus waiting.

---
_Auto-generated by `scripts/build_model_scoreboard.py` off the settlement tape; refreshes with each settle._
