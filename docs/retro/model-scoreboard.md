# Model scoreboard: Vault vs. the market

_Week 1 of the model-upgrade plan. Every number compares Vault's probability with the market's no-vig probability for the SAME bet (same line, same result). Log-loss: lower is better. **Skill** = 1 − Vault/market log-loss: above 0 means Vault knew something the market didn't. No-vig = power method._

## Props

```
market        at the CLOSE                                        at the OPEN                                         verdict (close)
all           n=9092  LL 0.7018 vs 0.6857  skill -0.024 z -7.3    n=8379  LL 0.6987 vs 0.6862  skill -0.018 z -5.5    market better than Vault
pass_att      n= 351  LL 0.7066 vs 0.6903  skill -0.024 z -1.7    n= 355  LL 0.7071 vs 0.6956  skill -0.017 z -1.1    level with the market (within noise)
pass_cmp      n= 369  LL 0.7045 vs 0.6911  skill -0.019 z -1.5    n= 365  LL 0.7007 vs 0.6876  skill -0.019 z -1.4    level with the market (within noise)
pass_td       n= 403  LL 0.6723 vs 0.6732  skill +0.001 z +0.1    n= 415  LL 0.6788 vs 0.6781  skill -0.001 z -0.1    level with the market (within noise)
pass_yd       n= 384  LL 0.7145 vs 0.6913  skill -0.034 z -2.3    n= 378  LL 0.7153 vs 0.6926  skill -0.033 z -2.2    market better than Vault
rec           n=2630  LL 0.6895 vs 0.6724  skill -0.026 z -4.4    n=2730  LL 0.6891 vs 0.6766  skill -0.018 z -3.3    market better than Vault
rec_yd        n=2757  LL 0.7018 vs 0.6918  skill -0.014 z -2.7    n=2141  LL 0.6994 vs 0.6913  skill -0.012 z -2.0    market better than Vault
rush_att      n=1110  LL 0.7055 vs 0.6935  skill -0.017 z -1.9    n=1084  LL 0.6948 vs 0.6911  skill -0.005 z -0.6    level with the market (within noise)
rush_yd       n=1088  LL 0.7317 vs 0.6939  skill -0.055 z -4.4    n= 911  LL 0.7288 vs 0.6945  skill -0.049 z -3.7    market better than Vault
```

### 0.5 lines: market vs. result (capture watch)

_0.5 lines were excluded until the price capture was fixed; this checks they stay clean. |z| of 3+ means the banked prices are coming from another line again._

```
market            n  market P(over)  over rate      z
all            1044             51%        56%   +3.3
pass_int        429             50%        53%   +1.3
pass_td          70             63%        60%   -0.5
rec             390             55%        63%   +3.2
rec_yd          114             40%        49%   +1.9
rush_att          5             63%        80%   +0.8
rush_yd          36             46%        42%   -0.5
```

### Props: line value and units on Vault's side

```
market         beat close  avg CLV    open: win   units    close: win   units
all                   58%   +0.1pp        53%   -166.4u         52%   -274.9u
pass_att              65%   +0.3pp        54%    +12.5u         53%     +3.5u
pass_cmp              58%   +0.0pp        47%    -42.3u         47%    -38.3u
pass_td               49%   -0.0pp        56%    -26.9u         55%    -23.7u
pass_yd               54%   +0.1pp        50%    -22.3u         50%    -20.9u
rec                   58%   +0.2pp        56%    +24.8u         54%     -5.6u
rec_yd                56%   -0.1pp        52%    -44.1u         52%    -40.5u
rush_att              60%   +0.4pp        53%     -4.9u         50%    -39.2u
rush_yd               59%   +0.1pp        49%    -60.5u         48%    -91.6u
```

## Game markets (at the close)

```
games   n= 616  LL 0.6947 vs 0.6692  skill -0.038 z -3.9    market better than Vault                 beat close   31%  units  -56.6u
ml      n= 184  LL 0.6272 vs 0.6129  skill -0.023 z -1.3    level with the market (within noise)     beat close   47%  units  -12.1u
spread  n= 213  LL 0.7253 vs 0.6939  skill -0.045 z -3.0    market better than Vault                 beat close   27%  units  -29.7u
total   n= 219  LL 0.7218 vs 0.6926  skill -0.042 z -2.4    market better than Vault                 beat close   22%  units  -14.7u
```

## News triggers (plan Week 3)

_Does fresh role news beat what the market already priced? Pre-game info only: a usage or snap-share jump or drop in the player's last game, or his position's top teammate not playing. **Go** only if Vault's big disagreements that agree with the news beat the ones without news._

```
trigger                   OPEN: over hit vs market said     CLOSE: over hit vs market said
mixed                     n= 436  49.3% vs  48.9%           n= 487  50.5% vs  49.0%
no news                   n=3561  48.9% vs  49.3%           n=3855  49.5% vs  49.4%
usage down                n=1209  48.5% vs  49.5%           n=1363  49.5% vs  49.2%
usage up / teammate out   n=4674  49.8% vs  49.7%           n=4994  49.7% vs  49.6%

Vault vs market disagreements of 8+ pts (close):
  against the news         n=1338  Vault's side won 672-666  skill -0.060 z -4.7
  agrees with the news     n= 794  Vault's side won 417-377  skill -0.028 z -1.8
  no news                  n=1258  Vault's side won 632-626  skill -0.045 z -3.5
```

## Sharp-book lead: does Pinnacle move first?

_When Pinnacle's no-vig line sat half a point or more off the recreational books 3+ hours out, did those books move toward it by kickoff? FanDuel is the control: an off-the-pack book gets pulled back toward the pack whoever it is, so Pinnacle only counts as sharp if it clearly beats FanDuel. Weeks 1-3 are replayed from the saved odds feed; later weeks are logged live._

```
spread  Pinnacle    n= 89  toward  55 / away  21  avg move toward +0.36 pts ±0.10
spread  FanDuel     n=128  toward  70 / away  45  avg move toward +0.01 pts ±0.14
        -> GO: Pinnacle leads the market
total   Pinnacle    n= 46  toward  27 / away  16  avg move toward +0.21 pts ±0.15
total   FanDuel     n=103  toward  65 / away  30  avg move toward +0.46 pts ±0.18
        -> too few games (46 of 50)
props   Pinnacle    n=459  toward 249 / away  40  net share toward +0.46 ±0.04
props   FanDuel     n=137  toward  70 / away  15  net share toward +0.40 ±0.08
props   DraftKings  n= 55  toward  20 / away  10  net share toward +0.18 ±0.13
        -> NO-GO: not ahead of the controls (+0.05, z +0.6)
```

## Signals: Kalshi, Polymarket sharp accounts, withheld props

_Logged live before kickoff, graded here. Context only until a row says GO (50+ bets and the side winning 2+ standard errors more often than its price said)._

```
Kalshi vs books (5+ pts apart)     n= 70  side won  42, price said   34.8  -> no edge yet (z +1.7)
  all Kalshi-priced lines: n=2783  log-loss Kalshi 0.6812  books 0.6823
Vault vs Kalshi (10+ pts, Kalshi)  n=182  side won  83, price said   97.7  -> no edge yet (z -2.2)
PM sharp $25k+ (all)               n= 38  side won  24, price said   18.2  -> tracking (38 of 50)
PM sharp vs crowd disagree         n=  9  side won   5, price said    3.6  -> tracking (9 of 50)
PM sharp with crowd                n= 17  side won  12, price said    9.3  -> tracking (17 of 50)
Withheld props (teammate out)      lines=1671  model lean won 880  overs hit 832  | would-be plays 11-15 -4.2u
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
Wk 15    583       63-65 +1.2u     65-63 +0.0u         3-3 +1.7u       3-3 +1.6u
all     7907    845-811 +34.0u  851-805 +10.6u       84-85 +2.5u     84-85 -1.4u
log-loss at the open, same 7907 props: market 0.6859  live model 0.6973  anchored 0.6853
```

## Timing: Best Bets by how early they posted (plan Weeks 3-4)

_Every Best Bets play (the locked card plus the background log), graded at the line and price it posted with, then re-priced at the close. If posting early is where the value is, the gap between the two should be widest in the earliest rows._

```
posted                 record  units posted  units at close  beat close
3+ days before          24-16         +7.5u           +6.0u       18/37
1-3 days before         26-18         +9.8u           +9.1u       13/43
6-24 hours before       20-21         -0.7u           -1.9u       15/39
under 6 hours           33-16        +15.0u          +11.0u       12/42
```

- Spread/total market = no-vig closing price at the number where banked (from Sep 28), else 50/50; Vault's cover chance uses its line and the fitted sd. ML = no-vig closing moneyline.

## By week (props at the close / games at the close)

```
Wk  1  props n= 514  LL 0.7137 vs 0.6891  skill -0.036 z -2.3     games n=  40  LL 0.7271 vs 0.6807  skill -0.068 z -1.6
Wk  2  props n= 553  LL 0.6919 vs 0.6826  skill -0.014 z -0.8     games n=  44  LL 0.7214 vs 0.6851  skill -0.053 z -1.2
Wk  3  props n= 590  LL 0.6974 vs 0.6883  skill -0.013 z -0.9     games n=  43  LL 0.6656 vs 0.6847  skill +0.028 z +0.7
Wk  4  props n= 676  LL 0.7079 vs 0.6950  skill -0.019 z -1.8     games n=  44  LL 0.6998 vs 0.6903  skill -0.014 z -0.4
Wk  5  props n= 597  LL 0.6944 vs 0.6794  skill -0.022 z -1.9     games n=  42  LL 0.6743 vs 0.6863  skill +0.017 z +0.6
Wk  6  props n= 585  LL 0.7006 vs 0.6834  skill -0.025 z -2.0     games n=  37  LL 0.7696 vs 0.7216  skill -0.067 z -2.4
Wk  7  props n= 587  LL 0.6877 vs 0.6835  skill -0.006 z -0.5     games n=  41  LL 0.7080 vs 0.6723  skill -0.053 z -1.3
Wk  8  props n= 608  LL 0.7138 vs 0.6850  skill -0.042 z -3.4     games n=  38  LL 0.6600 vs 0.6433  skill -0.026 z -0.9
Wk  9  props n= 624  LL 0.6999 vs 0.6856  skill -0.021 z -1.9     games n=  42  LL 0.6494 vs 0.6208  skill -0.046 z -1.5
Wk 10  props n= 622  LL 0.7036 vs 0.6937  skill -0.014 z -1.3     games n=  41  LL 0.6277 vs 0.6524  skill +0.038 z +1.0
Wk 11  props n= 582  LL 0.7047 vs 0.6860  skill -0.027 z -2.5     games n=  35  LL 0.7129 vs 0.6423  skill -0.110 z -2.4
Wk 12  props n= 670  LL 0.6882 vs 0.6823  skill -0.009 z -0.8     games n=  45  LL 0.7175 vs 0.6559  skill -0.094 z -2.0
Wk 13  props n= 596  LL 0.7144 vs 0.6942  skill -0.029 z -2.5     games n=  39  LL 0.7510 vs 0.7035  skill -0.068 z -1.6
Wk 14  props n= 678  LL 0.7073 vs 0.6752  skill -0.048 z -4.0     games n=  45  LL 0.6466 vs 0.6353  skill -0.018 z -0.7
Wk 15  props n= 610  LL 0.7020 vs 0.6828  skill -0.028 z -2.3     games n=  40  LL 0.7047 vs 0.6671  skill -0.056 z -1.8
```

## How to read this

- A model change ships only if it moves **skill** up on the markets it touches, over enough bets. **z** is the log-loss gap divided by its standard error on the same bets: 2 or more (either way) is a real difference, under 2 is noise. Below 30 bets the verdict says too few.
- CLV is the fast signal for game lines. For props it is weak (low limits let one bet push the line), so props lean on skill, calibration and units by market and side.
- Open vs. close units show what betting when Vault grades is worth versus waiting.

---
_Auto-generated by `scripts/build_model_scoreboard.py` off the settlement tape; refreshes with each settle._
