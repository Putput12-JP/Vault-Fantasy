# Model scoreboard: Vault vs. the market

_Week 1 of the model-upgrade plan. Every number compares Vault's probability with the market's no-vig probability for the SAME bet (same line, same result). Log-loss: lower is better. **Skill** = 1 − Vault/market log-loss: above 0 means Vault knew something the market didn't. No-vig = power method._

## Props

```
market        at the CLOSE                                        at the OPEN                                         verdict (close)
all           n=7225  LL 0.7004 vs 0.6862  skill -0.021 z -5.8    n=6642  LL 0.6984 vs 0.6871  skill -0.017 z -4.5    market better than Vault
pass_att      n= 274  LL 0.7121 vs 0.6908  skill -0.031 z -1.9    n= 278  LL 0.7138 vs 0.6944  skill -0.028 z -1.6    level with the market (within noise)
pass_cmp      n= 293  LL 0.7074 vs 0.6897  skill -0.026 z -1.8    n= 291  LL 0.7038 vs 0.6864  skill -0.025 z -1.6    level with the market (within noise)
pass_td       n= 332  LL 0.6631 vs 0.6679  skill +0.007 z +0.5    n= 337  LL 0.6727 vs 0.6788  skill +0.009 z +0.6    level with the market (within noise)
pass_yd       n= 305  LL 0.7157 vs 0.6909  skill -0.036 z -2.2    n= 304  LL 0.7159 vs 0.6923  skill -0.034 z -2.1    market better than Vault
rec           n=2104  LL 0.6897 vs 0.6747  skill -0.022 z -3.4    n=2168  LL 0.6897 vs 0.6792  skill -0.015 z -2.4    market better than Vault
rec_yd        n=2191  LL 0.7004 vs 0.6921  skill -0.012 z -2.0    n=1701  LL 0.6987 vs 0.6918  skill -0.010 z -1.6    level with the market (within noise)
rush_att      n= 879  LL 0.7077 vs 0.6943  skill -0.019 z -1.9    n= 855  LL 0.6972 vs 0.6904  skill -0.010 z -0.9    level with the market (within noise)
rush_yd       n= 847  LL 0.7222 vs 0.6939  skill -0.041 z -3.0    n= 708  LL 0.7227 vs 0.6951  skill -0.040 z -2.7    market better than Vault
```

### 0.5 lines: market vs. result (capture watch)

_0.5 lines were excluded until the price capture was fixed; this checks they stay clean. |z| of 3+ means the banked prices are coming from another line again._

```
market            n  market P(over)  over rate      z
all             814             52%        57%   +2.9
pass_int        350             50%        53%   +1.4
pass_td          60             63%        58%   -0.8
rec             297             55%        63%   +2.7
rec_yd           76             41%        50%   +1.7
rush_yd          29             45%        45%   -0.1
```

### Props: line value and units on Vault's side

```
market         beat close  avg CLV    open: win   units    close: win   units
all                   58%   +0.1pp        53%   -167.3u         52%   -271.5u
pass_att              65%   +0.3pp        52%     -0.6u         52%     -4.3u
pass_cmp              60%   +0.2pp        48%    -29.0u         48%    -28.4u
pass_td               49%   -0.0pp        56%    -18.4u         55%    -20.2u
pass_yd               56%   +0.1pp        50%    -21.9u         49%    -23.4u
rec                   58%   +0.1pp        56%    +21.5u         54%     +5.7u
rec_yd                57%   -0.1pp        51%    -50.1u         51%    -68.0u
rush_att              61%   +0.4pp        52%    -16.9u         50%    -40.4u
rush_yd               59%   +0.1pp        49%    -48.1u         48%    -78.6u
```

## Game markets (at the close)

```
games   n= 492  LL 0.6934 vs 0.6698  skill -0.035 z -3.1    market better than Vault                 beat close   29%  units  -41.7u
ml      n= 145  LL 0.6293 vs 0.6137  skill -0.025 z -1.2    level with the market (within noise)     beat close   43%  units   -7.8u
spread  n= 171  LL 0.7202 vs 0.6938  skill -0.038 z -2.3    market better than Vault                 beat close   25%  units  -22.1u
total   n= 176  LL 0.7201 vs 0.6926  skill -0.040 z -2.0    level with the market (within noise)     beat close   20%  units  -11.8u
```

## News triggers (plan Week 3)

_Does fresh role news beat what the market already priced? Pre-game info only: a usage or snap-share jump or drop in the player's last game, or his position's top teammate not playing. **Go** only if Vault's big disagreements that agree with the news beat the ones without news._

```
trigger                   OPEN: over hit vs market said     CLOSE: over hit vs market said
mixed                     n= 346  45.4% vs  49.2%           n= 389  44.5% vs  49.3%
no news                   n=2764  49.8% vs  49.3%           n=3024  50.1% vs  49.4%
usage down                n= 900  48.6% vs  49.5%           n=1009  49.3% vs  49.1%
usage up / teammate out   n=3798  48.8% vs  49.6%           n=4050  48.6% vs  49.6%

Vault vs market disagreements of 8+ pts (close):
  against the news         n=1081  Vault's side won 541-540  skill -0.063 z -4.4
  agrees with the news     n= 637  Vault's side won 342-295  skill -0.007 z -0.4
  no news                  n=1010  Vault's side won 518-492  skill -0.038 z -2.6
```

## Sharp-book lead: does Pinnacle move first?

_When Pinnacle's no-vig line sat half a point or more off the recreational books 3+ hours out, did those books move toward it by kickoff? FanDuel is the control: an off-the-pack book gets pulled back toward the pack whoever it is, so Pinnacle only counts as sharp if it clearly beats FanDuel. Weeks 1-3 are replayed from the saved odds feed; later weeks are logged live._

```
spread  Pinnacle    n= 89  toward  55 / away  21  avg move toward +0.36 pts ±0.10
spread  FanDuel     n=101  toward  58 / away  30  avg move toward +0.09 pts ±0.15
        -> NO-GO: not ahead of the control (+0.27 pts, z +1.5)
total   Pinnacle    n= 46  toward  27 / away  16  avg move toward +0.21 pts ±0.15
total   FanDuel     n= 74  toward  45 / away  23  avg move toward +0.43 pts ±0.17
        -> too few games (46 of 50)
props   Pinnacle    n=350  toward 185 / away  30  net share toward +0.44 ±0.05
props   FanDuel     n=104  toward  51 / away  11  net share toward +0.39 ±0.09
props   DraftKings  n= 46  toward  16 / away   8  net share toward +0.17 ±0.14
        -> NO-GO: not ahead of the controls (+0.06, z +0.6)
```

## Signals: Kalshi, Polymarket sharp accounts, withheld props

_Logged live before kickoff, graded here. Context only until a row says GO (50+ bets and the side winning 2+ standard errors more often than its price said)._

```
Kalshi vs books (5+ pts apart)     n= 58  side won  34, price said   28.3  -> no edge yet (z +1.5)
  all Kalshi-priced lines: n=2025  log-loss Kalshi 0.6827  books 0.6844
Vault vs Kalshi (10+ pts, Kalshi)  n=174  side won  80, price said   93.3  -> no edge yet (z -2.0)
PM sharp $25k+ (all)               n= 33  side won  22, price said   16.3  -> tracking (33 of 50)
PM sharp vs crowd disagree         n=  8  side won   5, price said    3.3  -> tracking (8 of 50)
PM sharp with crowd                n= 16  side won  12, price said    8.9  -> tracking (16 of 50)
Withheld props (teammate out)      lines=1050  model lean won 553  overs hit 513  | would-be plays 8-12 -4.2u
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
Wk 12    654      77-58 +18.1u    78-57 +17.4u         4-3 +0.5u       4-3 +0.1u
all     6170    655-600 +55.8u  652-603 +24.2u       74-68 +7.8u     74-68 +4.9u
log-loss at the open, same 6170 props: market 0.6867  live model 0.6966  anchored 0.6859
```

## Timing: Best Bets by how early they posted (plan Weeks 3-4)

_Every Best Bets play (the locked card plus the background log), graded at the line and price it posted with, then re-priced at the close. If posting early is where the value is, the gap between the two should be widest in the earliest rows._

```
posted                 record  units posted  units at close  beat close
3+ days before          19-14         +4.8u           +2.4u       17/31
1-3 days before         22-17         +6.6u           +6.4u       10/38
6-24 hours before       15-17         -2.0u           -3.1u       13/30
under 6 hours           25-14         +9.1u           +5.2u        8/32
```

- Spread/total market = no-vig closing price at the number where banked (from Sep 28), else 50/50; Vault's cover chance uses its line and the fitted sd. ML = no-vig closing moneyline.

## By week (props at the close / games at the close)

```
Wk  1  props n= 514  LL 0.7137 vs 0.6891  skill -0.036 z -2.3     games n=  40  LL 0.7260 vs 0.6807  skill -0.067 z -1.6
Wk  2  props n= 553  LL 0.6919 vs 0.6826  skill -0.014 z -0.8     games n=  44  LL 0.7203 vs 0.6851  skill -0.051 z -1.2
Wk  3  props n= 590  LL 0.6974 vs 0.6883  skill -0.013 z -0.9     games n=  43  LL 0.6656 vs 0.6847  skill +0.028 z +0.7
Wk  4  props n= 676  LL 0.7079 vs 0.6950  skill -0.019 z -1.8     games n=  44  LL 0.7001 vs 0.6903  skill -0.014 z -0.4
Wk  5  props n= 597  LL 0.6944 vs 0.6794  skill -0.022 z -1.9     games n=  42  LL 0.6743 vs 0.6863  skill +0.017 z +0.6
Wk  6  props n= 585  LL 0.7006 vs 0.6834  skill -0.025 z -2.0     games n=  37  LL 0.7685 vs 0.7216  skill -0.065 z -2.4
Wk  7  props n= 587  LL 0.6877 vs 0.6835  skill -0.006 z -0.5     games n=  41  LL 0.7074 vs 0.6723  skill -0.052 z -1.3
Wk  8  props n= 608  LL 0.7138 vs 0.6850  skill -0.042 z -3.4     games n=  38  LL 0.6597 vs 0.6433  skill -0.025 z -0.9
Wk  9  props n= 624  LL 0.6999 vs 0.6856  skill -0.021 z -1.9     games n=  42  LL 0.6492 vs 0.6208  skill -0.046 z -1.5
Wk 10  props n= 622  LL 0.7036 vs 0.6937  skill -0.014 z -1.3     games n=  41  LL 0.6281 vs 0.6524  skill +0.037 z +1.0
Wk 11  props n= 582  LL 0.7047 vs 0.6860  skill -0.027 z -2.5     games n=  35  LL 0.7109 vs 0.6423  skill -0.107 z -2.4
Wk 12  props n= 687  LL 0.6903 vs 0.6821  skill -0.012 z -1.1     games n=  45  LL 0.7167 vs 0.6559  skill -0.093 z -2.0
```

## How to read this

- A model change ships only if it moves **skill** up on the markets it touches, over enough bets. **z** is the log-loss gap divided by its standard error on the same bets: 2 or more (either way) is a real difference, under 2 is noise. Below 30 bets the verdict says too few.
- CLV is the fast signal for game lines. For props it is weak (low limits let one bet push the line), so props lean on skill, calibration and units by market and side.
- Open vs. close units show what betting when Vault grades is worth versus waiting.

---
_Auto-generated by `scripts/build_model_scoreboard.py` off the settlement tape; refreshes with each settle._
