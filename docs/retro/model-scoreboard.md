# Model scoreboard: Vault vs. the market

_Week 1 of the model-upgrade plan. Every number compares Vault's probability with the market's no-vig probability for the SAME bet (same line, same result). Log-loss: lower is better. **Skill** = 1 − Vault/market log-loss: above 0 means Vault knew something the market didn't. No-vig = power method._

## Props

```
market        at the CLOSE                                        at the OPEN                                         verdict (close)
all           n=9320  LL 0.7022 vs 0.6856  skill -0.024 z -7.7    n=8605  LL 0.6991 vs 0.6857  skill -0.020 z -6.1    market better than Vault
pass_att      n= 360  LL 0.7050 vs 0.6904  skill -0.021 z -1.6    n= 364  LL 0.7047 vs 0.6951  skill -0.014 z -0.9    level with the market (within noise)
pass_cmp      n= 378  LL 0.7059 vs 0.6910  skill -0.021 z -1.7    n= 374  LL 0.7012 vs 0.6875  skill -0.020 z -1.5    level with the market (within noise)
pass_td       n= 412  LL 0.6721 vs 0.6742  skill +0.003 z +0.2    n= 424  LL 0.6784 vs 0.6790  skill +0.001 z +0.1    level with the market (within noise)
pass_yd       n= 393  LL 0.7147 vs 0.6915  skill -0.034 z -2.4    n= 387  LL 0.7152 vs 0.6922  skill -0.033 z -2.3    market better than Vault
rec           n=2697  LL 0.6903 vs 0.6724  skill -0.026 z -4.6    n=2805  LL 0.6894 vs 0.6755  skill -0.021 z -3.7    market better than Vault
rec_yd        n=2828  LL 0.7022 vs 0.6915  skill -0.015 z -3.0    n=2208  LL 0.7004 vs 0.6908  skill -0.014 z -2.5    market better than Vault
rush_att      n=1137  LL 0.7051 vs 0.6932  skill -0.017 z -1.9    n=1110  LL 0.6942 vs 0.6902  skill -0.006 z -0.6    level with the market (within noise)
rush_yd       n=1115  LL 0.7330 vs 0.6937  skill -0.057 z -4.6    n= 933  LL 0.7310 vs 0.6947  skill -0.052 z -3.9    market better than Vault
```

### 0.5 lines: market vs. result (capture watch)

_0.5 lines were excluded until the price capture was fixed; this checks they stay clean. |z| of 3+ means the banked prices are coming from another line again._

```
market            n  market P(over)  over rate      z
all            1082             51%        56%   +2.9
pass_int        438             50%        52%   +1.1
pass_td          72             62%        60%   -0.5
rec             407             54%        61%   +2.8
rec_yd          121             40%        48%   +1.8
rush_att          7             64%        86%   +1.2
rush_yd          37             46%        43%   -0.3
```

### Props: line value and units on Vault's side

```
market         beat close  avg CLV    open: win   units    close: win   units
all                   58%   +0.1pp        53%   -218.7u         52%   -321.2u
pass_att              65%   +0.3pp        55%    +16.5u         54%     +7.9u
pass_cmp              58%   +0.1pp        47%    -45.6u         47%    -41.9u
pass_td               49%   -0.0pp        56%    -22.2u         55%    -18.7u
pass_yd               53%   +0.1pp        50%    -25.8u         50%    -24.1u
rec                   58%   +0.2pp        56%    +13.2u         54%    -12.2u
rec_yd                56%   -0.0pp        51%    -60.6u         52%    -55.1u
rush_att              60%   +0.4pp        53%     -8.0u         50%    -41.2u
rush_yd               59%   +0.1pp        49%    -67.3u         48%    -98.1u
```

## Game markets (at the close)

```
games   n= 631  LL 0.6944 vs 0.6707  skill -0.035 z -3.7    market better than Vault                 beat close   31%  units  -52.7u
ml      n= 189  LL 0.6293 vs 0.6183  skill -0.018 z -1.0    level with the market (within noise)     beat close   47%  units   -5.9u
spread  n= 218  LL 0.7224 vs 0.6936  skill -0.042 z -2.9    market better than Vault                 beat close   27%  units  -30.9u
total   n= 224  LL 0.7221 vs 0.6926  skill -0.043 z -2.4    market better than Vault                 beat close   21%  units  -15.9u
```

## News triggers (plan Week 3)

_Does fresh role news beat what the market already priced? Pre-game info only: a usage or snap-share jump or drop in the player's last game, or his position's top teammate not playing. **Go** only if Vault's big disagreements that agree with the news beat the ones without news._

```
trigger                   OPEN: over hit vs market said     CLOSE: over hit vs market said
mixed                     n= 461  48.2% vs  49.1%           n= 516  49.6% vs  49.2%
no news                   n=3590  48.7% vs  49.3%           n=3883  49.2% vs  49.4%
usage down                n=1242  48.0% vs  49.4%           n=1398  49.1% vs  49.2%
usage up / teammate out   n=4848  49.8% vs  49.7%           n=5168  49.8% vs  49.6%

Vault vs market disagreements of 8+ pts (close):
  against the news         n=1382  Vault's side won 686-696  skill -0.066 z -5.2
  agrees with the news     n= 831  Vault's side won 438-393  skill -0.026 z -1.7
  no news                  n=1264  Vault's side won 634-630  skill -0.046 z -3.5
```

## Sharp-book lead: does Pinnacle move first?

_When Pinnacle's no-vig line sat half a point or more off the recreational books 3+ hours out, did those books move toward it by kickoff? FanDuel is the control: an off-the-pack book gets pulled back toward the pack whoever it is, so Pinnacle only counts as sharp if it clearly beats FanDuel. Weeks 1-3 are replayed from the saved odds feed; later weeks are logged live._

```
spread  Pinnacle    n= 89  toward  55 / away  21  avg move toward +0.36 pts ±0.10
spread  FanDuel     n=131  toward  70 / away  47  avg move toward -0.00 pts ±0.13
        -> GO: Pinnacle leads the market
total   Pinnacle    n= 46  toward  27 / away  16  avg move toward +0.21 pts ±0.15
total   FanDuel     n=107  toward  68 / away  31  avg move toward +0.47 pts ±0.18
        -> too few games (46 of 50)
props   Pinnacle    n=502  toward 273 / away  43  net share toward +0.46 ±0.04
props   FanDuel     n=148  toward  75 / away  16  net share toward +0.40 ±0.07
props   DraftKings  n= 58  toward  21 / away  10  net share toward +0.19 ±0.13
        -> NO-GO: not ahead of the controls (+0.06, z +0.7)
```

## Signals: Kalshi, Polymarket sharp accounts, withheld props

_Logged live before kickoff, graded here. Context only until a row says GO (50+ bets and the side winning 2+ standard errors more often than its price said)._

```
Kalshi vs books (5+ pts apart)     n= 75  side won  45, price said   37.2  -> no edge yet (z +1.8)
  all Kalshi-priced lines: n=2901  log-loss Kalshi 0.6807  books 0.6819
Vault vs Kalshi (10+ pts, Kalshi)  n=185  side won  86, price said   99.4  -> no edge yet (z -2.0)
PM sharp $25k+ (all)               n= 39  side won  25, price said   18.6  -> tracking (39 of 50)
PM sharp vs crowd disagree         n=  9  side won   5, price said    3.6  -> tracking (9 of 50)
PM sharp with crowd                n= 18  side won  13, price said    9.6  -> tracking (18 of 50)
Withheld props (teammate out)      lines=1763  model lean won 920  overs hit 877  | would-be plays 13-17 -4.3u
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
Wk 16    128       11-19 -7.5u     12-18 -6.1u         3-0 +3.6u       3-0 +3.1u
all     8133    865-850 +15.9u   872-843 -7.2u       87-87 +5.2u     87-87 +0.5u
log-loss at the open, same 8133 props: market 0.6853  live model 0.6978  anchored 0.6849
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
Wk 16  props n= 128  LL 0.7175 vs 0.6766  skill -0.060 z -2.2     games n=   9  LL 0.6613 vs 0.6026  skill -0.097 z -1.3
```

## How to read this

- A model change ships only if it moves **skill** up on the markets it touches, over enough bets. **z** is the log-loss gap divided by its standard error on the same bets: 2 or more (either way) is a real difference, under 2 is noise. Below 30 bets the verdict says too few.
- CLV is the fast signal for game lines. For props it is weak (low limits let one bet push the line), so props lean on skill, calibration and units by market and side.
- Open vs. close units show what betting when Vault grades is worth versus waiting.

---
_Auto-generated by `scripts/build_model_scoreboard.py` off the settlement tape; refreshes with each settle._
