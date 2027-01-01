# Model scoreboard: Vault vs. the market

_Week 1 of the model-upgrade plan. Every number compares Vault's probability with the market's no-vig probability for the SAME bet (same line, same result). Log-loss: lower is better. **Skill** = 1 − Vault/market log-loss: above 0 means Vault knew something the market didn't. No-vig = power method._

## Props

```
market        at the CLOSE                                        at the OPEN                                         verdict (close)
all           n=9953  LL 0.7019 vs 0.6857  skill -0.024 z -7.8    n=9201  LL 0.6989 vs 0.6856  skill -0.019 z -6.2    market better than Vault
pass_att      n= 385  LL 0.7050 vs 0.6903  skill -0.021 z -1.6    n= 391  LL 0.7046 vs 0.6948  skill -0.014 z -1.0    level with the market (within noise)
pass_cmp      n= 404  LL 0.7068 vs 0.6912  skill -0.023 z -1.9    n= 401  LL 0.7033 vs 0.6882  skill -0.022 z -1.7    level with the market (within noise)
pass_rush_yd  n=   2  LL 0.8040 vs 0.6955  skill -0.156 z -0.3    n=   2  LL 0.7352 vs 0.6978  skill -0.054 z -0.1    too few to read
pass_td       n= 438  LL 0.6679 vs 0.6704  skill +0.004 z +0.3    n= 451  LL 0.6745 vs 0.6745  skill +0.000 z +0.0    level with the market (within noise)
pass_yd       n= 420  LL 0.7151 vs 0.6916  skill -0.034 z -2.5    n= 413  LL 0.7140 vs 0.6923  skill -0.031 z -2.2    market better than Vault
rec           n=2868  LL 0.6901 vs 0.6723  skill -0.026 z -4.7    n=2992  LL 0.6893 vs 0.6758  skill -0.020 z -3.6    market better than Vault
rec_yd        n=3019  LL 0.7013 vs 0.6917  skill -0.014 z -2.7    n=2362  LL 0.6997 vs 0.6908  skill -0.013 z -2.4    market better than Vault
rush_att      n=1217  LL 0.7061 vs 0.6942  skill -0.017 z -2.0    n=1184  LL 0.6948 vs 0.6895  skill -0.008 z -0.9    level with the market (within noise)
rush_rec_yd   n=   3  LL 0.5278 vs 0.6993  skill +0.245 z +1.9    n=   3  LL 0.5076 vs 0.6962  skill +0.271 z +3.3    too few to read
rush_yd       n=1197  LL 0.7333 vs 0.6940  skill -0.057 z -4.7    n=1002  LL 0.7318 vs 0.6951  skill -0.053 z -4.1    market better than Vault
```

### 0.5 lines: market vs. result (capture watch)

_0.5 lines were excluded until the price capture was fixed; this checks they stay clean. |z| of 3+ means the banked prices are coming from another line again._

```
market            n  market P(over)  over rate      z
all            1172             51%        56%   +3.2
pass_int        463             50%        52%   +0.8
pass_td          75             63%        59%   -0.7
rec             446             54%        62%   +3.2
rec_yd          140             40%        49%   +2.2
rush_att          8             60%        88%   +1.6
rush_yd          39             46%        44%   -0.3
```

### Props: line value and units on Vault's side

```
market         beat close  avg CLV    open: win   units    close: win   units
all                   58%   +0.2pp        53%   -196.1u         52%   -314.1u
pass_att              66%   +0.4pp        55%    +19.9u         53%     +7.7u
pass_cmp              59%   +0.2pp        46%    -51.5u         47%    -46.0u
pass_rush_yd          59%   +0.1pp        52%     -4.9u         50%    -15.7u
pass_td               49%   +0.0pp        57%    -20.0u         56%    -14.9u
pass_yd               55%   +0.1pp        50%    -27.3u         50%    -26.9u
rec                   59%   +0.2pp        56%    +27.3u         54%     +0.7u
rec_yd                56%   -0.0pp        52%    -46.5u         52%    -41.4u
rush_att              59%   +0.3pp        53%    -12.8u         50%    -46.1u
rush_rec_yd           63%   -0.1pp        53%     -0.1u         52%    -10.9u
rush_yd               58%   +0.1pp        49%    -77.0u         48%   -117.0u
```

## Game markets (at the close)

```
games   n= 670  LL 0.6958 vs 0.6693  skill -0.040 z -4.2    market better than Vault                 beat close   30%  units  -61.5u
ml      n= 201  LL 0.6285 vs 0.6138  skill -0.024 z -1.4    level with the market (within noise)     beat close   45%  units   -8.7u
spread  n= 231  LL 0.7265 vs 0.6933  skill -0.048 z -3.3    market better than Vault                 beat close   26%  units  -34.4u
total   n= 238  LL 0.7227 vs 0.6930  skill -0.043 z -2.5    market better than Vault                 beat close   21%  units  -18.4u
```

## News triggers (plan Week 3)

_Does fresh role news beat what the market already priced? Pre-game info only: a usage or snap-share jump or drop in the player's last game, or his position's top teammate not playing. **Go** only if Vault's big disagreements that agree with the news beat the ones without news._

```
trigger                   OPEN: over hit vs market said     CLOSE: over hit vs market said
mixed                     n= 485  48.2% vs  49.1%           n= 543  49.9% vs  49.1%
no news                   n=3881  48.8% vs  49.3%           n=4187  49.1% vs  49.4%
usage down                n=1334  48.5% vs  49.4%           n=1501  49.5% vs  49.1%
usage up / teammate out   n=5145  49.4% vs  49.7%           n=5483  49.2% vs  49.6%

Vault vs market disagreements of 8+ pts (close):
  against the news         n=1464  Vault's side won 728-736  skill -0.067 z -5.5
  agrees with the news     n= 880  Vault's side won 460-420  skill -0.029 z -1.9
  no news                  n=1362  Vault's side won 692-670  skill -0.039 z -3.1
```

## Sharp-book lead: does Pinnacle move first?

_When Pinnacle's no-vig line sat half a point or more off the recreational books 3+ hours out, did those books move toward it by kickoff? FanDuel is the control: an off-the-pack book gets pulled back toward the pack whoever it is, so Pinnacle only counts as sharp if it clearly beats FanDuel. Weeks 1-3 are replayed from the saved odds feed; later weeks are logged live._

```
spread  Pinnacle    n= 89  toward  55 / away  21  avg move toward +0.36 pts ±0.10
spread  FanDuel     n=139  toward  75 / away  50  avg move toward +0.01 pts ±0.13
        -> GO: Pinnacle leads the market
total   Pinnacle    n= 46  toward  27 / away  16  avg move toward +0.21 pts ±0.15
total   FanDuel     n=114  toward  73 / away  33  avg move toward +0.51 pts ±0.17
        -> too few games (46 of 50)
props   Pinnacle    n=605  toward 326 / away  57  net share toward +0.45 ±0.04
props   FanDuel     n=280  toward 148 / away  31  net share toward +0.42 ±0.05
props   DraftKings  n=164  toward  54 / away  35  net share toward +0.12 ±0.08
        -> NO-GO: not ahead of the controls (+0.03, z +0.4)
```

## Signals: Kalshi, Polymarket sharp accounts, withheld props

_Logged live before kickoff, graded here. Context only until a row says GO (50+ bets and the side winning 2+ standard errors more often than its price said)._

```
Kalshi vs books (5+ pts apart)     n= 93  side won  50, price said   46.2  -> no edge yet (z +0.8)
  all Kalshi-priced lines: n=3258  log-loss Kalshi 0.6822  books 0.683
Vault vs Kalshi (10+ pts, Kalshi)  n=187  side won  88, price said  100.8  -> no edge yet (z -1.9)
PM sharp $25k+ (all)               n= 41  side won  26, price said   20.0  -> tracking (41 of 50)
PM sharp vs crowd disagree         n=  9  side won   5, price said    3.6  -> tracking (9 of 50)
PM sharp with crowd                n= 19  side won  14, price said   10.6  -> tracking (19 of 50)
Withheld props (teammate out)      lines=2036  model lean won 1057  overs hit 1001  | would-be plays 13-17 -4.3u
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
Wk 16    683       79-87 -2.1u     81-85 -3.6u         3-3 +0.6u       3-3 +0.1u
Wk 17     41         7-4 +3.3u       7-4 +3.3u                 –               –
all     8729    940-922 +24.6u   948-914 -1.5u       87-90 +2.1u     87-90 -2.5u
log-loss at the open, same 8729 props: market 0.6852  live model 0.6976  anchored 0.6848
```

## Timing: Best Bets by how early they posted (plan Weeks 3-4)

_Every Best Bets play (the locked card plus the background log), graded at the line and price it posted with, then re-priced at the close. If posting early is where the value is, the gap between the two should be widest in the earliest rows._

```
posted                 record  units posted  units at close  beat close
3+ days before          24-16         +7.5u           +6.0u       18/37
1-3 days before         28-21         +9.2u           +8.5u       14/48
6-24 hours before       20-23         -2.7u           -3.9u       15/41
under 6 hours           35-18        +15.1u          +11.0u       13/46
```

- Spread/total market = no-vig closing price at the number where banked (from Sep 28), else 50/50; Vault's cover chance uses its line and the fitted sd. ML = no-vig closing moneyline.

## By week (props at the close / games at the close)

```
Wk  1  props n= 514  LL 0.7137 vs 0.6891  skill -0.036 z -2.3     games n=  40  LL 0.7264 vs 0.6807  skill -0.067 z -1.6
Wk  2  props n= 553  LL 0.6919 vs 0.6826  skill -0.014 z -0.8     games n=  44  LL 0.7207 vs 0.6851  skill -0.052 z -1.2
Wk  3  props n= 590  LL 0.6974 vs 0.6883  skill -0.013 z -0.9     games n=  43  LL 0.6657 vs 0.6847  skill +0.028 z +0.7
Wk  4  props n= 676  LL 0.7079 vs 0.6950  skill -0.019 z -1.8     games n=  44  LL 0.7003 vs 0.6903  skill -0.015 z -0.4
Wk  5  props n= 597  LL 0.6944 vs 0.6794  skill -0.022 z -1.9     games n=  42  LL 0.6743 vs 0.6863  skill +0.017 z +0.6
Wk  6  props n= 585  LL 0.7006 vs 0.6834  skill -0.025 z -2.0     games n=  37  LL 0.7690 vs 0.7216  skill -0.066 z -2.4
Wk  7  props n= 587  LL 0.6877 vs 0.6835  skill -0.006 z -0.5     games n=  41  LL 0.7077 vs 0.6723  skill -0.053 z -1.3
Wk  8  props n= 608  LL 0.7138 vs 0.6850  skill -0.042 z -3.4     games n=  38  LL 0.6598 vs 0.6433  skill -0.026 z -0.9
Wk  9  props n= 624  LL 0.6999 vs 0.6856  skill -0.021 z -1.9     games n=  42  LL 0.6494 vs 0.6208  skill -0.046 z -1.5
Wk 10  props n= 622  LL 0.7036 vs 0.6937  skill -0.014 z -1.3     games n=  41  LL 0.6280 vs 0.6524  skill +0.037 z +1.0
Wk 11  props n= 582  LL 0.7047 vs 0.6860  skill -0.027 z -2.5     games n=  35  LL 0.7115 vs 0.6423  skill -0.108 z -2.4
Wk 12  props n= 670  LL 0.6882 vs 0.6823  skill -0.009 z -0.8     games n=  45  LL 0.7173 vs 0.6559  skill -0.094 z -2.0
Wk 13  props n= 596  LL 0.7144 vs 0.6942  skill -0.029 z -2.5     games n=  39  LL 0.7503 vs 0.7035  skill -0.067 z -1.5
Wk 14  props n= 678  LL 0.7073 vs 0.6752  skill -0.048 z -4.0     games n=  45  LL 0.6467 vs 0.6353  skill -0.018 z -0.7
Wk 15  props n= 710  LL 0.7047 vs 0.6837  skill -0.031 z -2.7     games n=  46  LL 0.7162 vs 0.7008  skill -0.022 z -0.7
Wk 16  props n= 717  LL 0.7005 vs 0.6843  skill -0.024 z -2.2     games n=  45  LL 0.7112 vs 0.6458  skill -0.101 z -2.8
Wk 17  props n=  44  LL 0.7089 vs 0.6934  skill -0.022 z -0.3     games n=   3  LL 0.5295 vs 0.5314  skill +0.004 z +0.0
```

## How to read this

- A model change ships only if it moves **skill** up on the markets it touches, over enough bets. **z** is the log-loss gap divided by its standard error on the same bets: 2 or more (either way) is a real difference, under 2 is noise. Below 30 bets the verdict says too few.
- CLV is the fast signal for game lines. For props it is weak (low limits let one bet push the line), so props lean on skill, calibration and units by market and side.
- Open vs. close units show what betting when Vault grades is worth versus waiting.

---
_Auto-generated by `scripts/build_model_scoreboard.py` off the settlement tape; refreshes with each settle._
