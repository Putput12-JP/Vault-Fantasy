# Model scoreboard: Vault vs. the market

_Week 1 of the model-upgrade plan. Every number compares Vault's probability with the market's no-vig probability for the SAME bet (same line, same result). Log-loss: lower is better. **Skill** = 1 − Vault/market log-loss: above 0 means Vault knew something the market didn't. No-vig = power method._

## Props

```
market        at the CLOSE                                        at the OPEN                                         verdict (close)
all           n=9505  LL 0.7065 vs 0.6859  skill -0.030 z -9.3    n=8679  LL 0.7003 vs 0.6860  skill -0.021 z -6.4    market better than Vault
pass_att      n= 386  LL 0.7062 vs 0.6908  skill -0.022 z -1.7    n= 390  LL 0.7043 vs 0.6941  skill -0.015 z -1.0    level with the market (within noise)
pass_cmp      n= 399  LL 0.7105 vs 0.6930  skill -0.025 z -2.0    n= 395  LL 0.7034 vs 0.6894  skill -0.020 z -1.5    level with the market (within noise)
pass_td       n= 408  LL 0.6690 vs 0.6706  skill +0.002 z +0.2    n= 423  LL 0.6788 vs 0.6790  skill +0.000 z +0.0    level with the market (within noise)
pass_yd       n= 413  LL 0.7149 vs 0.6913  skill -0.034 z -2.5    n= 404  LL 0.7144 vs 0.6923  skill -0.032 z -2.3    market better than Vault
rec           n=2712  LL 0.6953 vs 0.6738  skill -0.032 z -5.4    n=2817  LL 0.6914 vs 0.6759  skill -0.023 z -4.0    market better than Vault
rec_yd        n=2863  LL 0.7073 vs 0.6915  skill -0.023 z -4.1    n=2166  LL 0.7000 vs 0.6913  skill -0.013 z -2.2    market better than Vault
rush_att      n=1164  LL 0.7118 vs 0.6920  skill -0.029 z -3.1    n=1126  LL 0.6992 vs 0.6899  skill -0.013 z -1.4    market better than Vault
rush_yd       n=1160  LL 0.7347 vs 0.6935  skill -0.059 z -4.8    n= 958  LL 0.7292 vs 0.6947  skill -0.050 z -3.8    market better than Vault
```

### 0.5 lines: market vs. result (capture watch)

_0.5 lines were excluded until the price capture was fixed; this checks they stay clean. |z| of 3+ means the banked prices are coming from another line again._

```
market            n  market P(over)  over rate      z
all            1113             51%        56%   +2.8
pass_int        444             50%        53%   +1.2
pass_td          77             62%        61%   -0.2
rec             421             55%        61%   +2.7
rec_yd          128             40%        47%   +1.5
rush_att          5             63%        80%   +0.8
rush_yd          38             46%        42%   -0.5
```

### Props: line value and units on Vault's side

```
market         beat close  avg CLV    open: win   units    close: win   units
all                   58%   +0.1pp        53%   -228.2u         52%   -316.0u
pass_att              66%   +0.3pp        54%    +14.8u         54%    +10.3u
pass_cmp              59%   +0.1pp        46%    -51.1u         46%    -49.0u
pass_td               49%   -0.2pp        56%    -23.3u         55%    -22.5u
pass_yd               56%   +0.1pp        50%    -26.0u         50%    -23.7u
rec                   59%   +0.2pp        56%     +7.8u         54%    -12.9u
rec_yd                56%   -0.0pp        52%    -53.1u         52%    -44.9u
rush_att              60%   +0.3pp        52%    -28.0u         50%    -54.9u
rush_yd               59%   +0.1pp        50%    -56.1u         49%    -90.4u
```

## Game markets (at the close)

```
games   n= 628  LL 0.6949 vs 0.6709  skill -0.036 z -3.7    market better than Vault                 beat close   31%  units  -51.6u
ml      n= 188  LL 0.6298 vs 0.6189  skill -0.018 z -1.0    level with the market (within noise)     beat close   46%  units   -4.9u
spread  n= 217  LL 0.7225 vs 0.6937  skill -0.042 z -2.9    market better than Vault                 beat close   27%  units  -29.9u
total   n= 223  LL 0.7229 vs 0.6926  skill -0.044 z -2.5    market better than Vault                 beat close   22%  units  -16.8u
```

## News triggers (plan Week 3)

_Does fresh role news beat what the market already priced? Pre-game info only: a usage or snap-share jump or drop in the player's last game, or his position's top teammate not playing. **Go** only if Vault's big disagreements that agree with the news beat the ones without news._

```
trigger                   OPEN: over hit vs market said     CLOSE: over hit vs market said
mixed                     n= 475  49.7% vs  49.2%           n= 537  49.5% vs  49.2%
no news                   n=3606  48.4% vs  49.4%           n=3944  48.9% vs  49.4%
usage down                n=1279  47.8% vs  49.4%           n=1459  49.0% vs  49.2%
usage up / teammate out   n=4967  49.6% vs  49.7%           n=5336  49.5% vs  49.6%

Vault vs market disagreements of 8+ pts (close):
  against the news         n=1433  Vault's side won 708-725  skill -0.070 z -5.6
  agrees with the news     n= 888  Vault's side won 455-433  skill -0.043 z -2.8
  no news                  n=1306  Vault's side won 648-658  skill -0.063 z -4.7
```

## Sharp-book lead: does Pinnacle move first?

_When Pinnacle's no-vig line sat half a point or more off the recreational books 3+ hours out, did those books move toward it by kickoff? FanDuel is the control: an off-the-pack book gets pulled back toward the pack whoever it is, so Pinnacle only counts as sharp if it clearly beats FanDuel. Weeks 1-3 are replayed from the saved odds feed; later weeks are logged live._

```
spread  Pinnacle    n= 89  toward  55 / away  21  avg move toward +0.36 pts ±0.10
spread  FanDuel     n=130  toward  70 / away  46  avg move toward +0.00 pts ±0.13
        -> GO: Pinnacle leads the market
total   Pinnacle    n= 46  toward  27 / away  16  avg move toward +0.21 pts ±0.15
total   FanDuel     n=106  toward  67 / away  31  avg move toward +0.44 pts ±0.18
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
  all Kalshi-priced lines: n=2880  log-loss Kalshi 0.6808  books 0.6819
Vault vs Kalshi (10+ pts, Kalshi)  n=186  side won  86, price said   99.9  -> no edge yet (z -2.1)
PM sharp $25k+ (all)               n= 39  side won  25, price said   18.6  -> tracking (39 of 50)
PM sharp vs crowd disagree         n=  9  side won   5, price said    3.6  -> tracking (9 of 50)
PM sharp with crowd                n= 18  side won  13, price said    9.6  -> tracking (18 of 50)
Withheld props (teammate out)      lines=1783  model lean won 935  overs hit 887  | would-be plays 13-17 -4.3u
```

## Anchored shadow: live grades vs market-anchored grades (Week 4 retro)

_The anchored grade starts from the no-vig opening price and moves toward Vault only as far as Vault's measured skill in that market (weights fit on earlier weeks only, so every row is out of sample). Shadow only: the board still shows live grades. Switch only if the anchored A/B beat the live A/B on fresh weeks and its log-loss stays below the market's._

```
week    rows    live A/B: open           close   anchored A/B: open           close
Wk 2     523      88-72 +11.0u     88-72 +9.1u                 –               –
Wk 3     516       68-65 +3.3u     66-67 -1.2u       17-17 +1.2u     18-16 +2.9u
Wk 4     651      75-66 +10.8u     74-67 +5.6u         9-7 +2.0u       9-7 +2.0u
Wk 5     576       58-58 -1.4u     57-59 -6.9u        11-5 +5.3u      11-5 +4.7u
Wk 6     553       46-56 -9.0u     49-53 -6.3u         5-4 +1.0u       5-4 +1.4u
Wk 7     547       41-40 +2.3u     42-39 +2.5u         6-7 -0.5u       6-7 -0.5u
Wk 8     555       38-45 -5.1u     39-44 -6.1u         6-7 -0.8u       6-7 -1.1u
Wk 9     561       57-48 +6.3u     59-46 +7.9u         5-2 +3.1u       5-2 +2.5u
Wk 10    569      66-45 +22.9u    65-46 +15.2u         1-4 -3.1u       1-4 -3.1u
Wk 11    563       60-66 -5.2u    58-68 -10.5u         6-5 -0.3u       5-6 -2.0u
Wk 12    651      81-60 +19.7u    82-59 +19.1u         6-3 +1.9u       6-3 +1.7u
Wk 13    544       61-56 +4.2u     65-52 +8.7u         4-8 -4.2u       4-8 -4.5u
Wk 14    632      64-92 -30.8u    67-89 -25.9u         4-8 -4.4u       4-8 -4.6u
Wk 15    689       74-87 -9.5u    76-85 -11.7u         2-3 +1.3u       2-3 +1.1u
Wk 16     78        9-12 -2.5u     10-11 -1.2u         3-0 +3.6u       3-0 +3.1u
all     8208    886-868 +17.1u   897-857 -1.7u       85-80 +5.8u     85-80 +3.6u
log-loss at the open, same 8208 props: market 0.6855  live model 0.6991  anchored 0.6854
```

## Timing: Best Bets by how early they posted (plan Weeks 3-4)

_Every Best Bets play (the locked card plus the background log), graded at the line and price it posted with, then re-priced at the close. If posting early is where the value is, the gap between the two should be widest in the earliest rows._

```
posted                 record  units posted  units at close  beat close
3+ days before          24-16         +7.5u           +6.2u       19/38
1-3 days before         27-18        +11.0u          +10.2u       14/44
6-24 hours before       20-22         -1.7u           -2.1u       17/40
under 6 hours           34-17        +14.9u          +11.2u       16/46
```

- Spread/total market = no-vig closing price at the number where banked (from Sep 28), else 50/50; Vault's cover chance uses its line and the fitted sd. ML = no-vig closing moneyline.

## By week (props at the close / games at the close)

```
Wk  1  props n= 533  LL 0.7365 vs 0.6972  skill -0.057 z -3.4     games n=  40  LL 0.7254 vs 0.6807  skill -0.066 z -1.6
Wk  2  props n= 587  LL 0.7003 vs 0.6837  skill -0.024 z -1.4     games n=  44  LL 0.7196 vs 0.6851  skill -0.051 z -1.2
Wk  3  props n= 676  LL 0.7256 vs 0.6838  skill -0.061 z -4.0     games n=  43  LL 0.6656 vs 0.6847  skill +0.028 z +0.7
Wk  4  props n= 692  LL 0.7087 vs 0.6948  skill -0.020 z -1.9     games n=  44  LL 0.7003 vs 0.6903  skill -0.015 z -0.4
Wk  5  props n= 607  LL 0.6958 vs 0.6788  skill -0.025 z -2.2     games n=  42  LL 0.6743 vs 0.6863  skill +0.017 z +0.6
Wk  6  props n= 593  LL 0.7030 vs 0.6829  skill -0.029 z -2.3     games n=  37  LL 0.7679 vs 0.7216  skill -0.064 z -2.3
Wk  7  props n= 593  LL 0.6889 vs 0.6835  skill -0.008 z -0.7     games n=  41  LL 0.7071 vs 0.6723  skill -0.052 z -1.2
Wk  8  props n= 613  LL 0.7147 vs 0.6850  skill -0.043 z -3.5     games n=  38  LL 0.6595 vs 0.6433  skill -0.025 z -0.9
Wk  9  props n= 631  LL 0.7006 vs 0.6857  skill -0.022 z -1.9     games n=  42  LL 0.6491 vs 0.6208  skill -0.046 z -1.5
Wk 10  props n= 627  LL 0.7036 vs 0.6942  skill -0.013 z -1.3     games n=  41  LL 0.6283 vs 0.6524  skill +0.037 z +1.0
Wk 11  props n= 591  LL 0.7044 vs 0.6861  skill -0.027 z -2.4     games n=  35  LL 0.7098 vs 0.6423  skill -0.105 z -2.4
Wk 12  props n= 682  LL 0.6903 vs 0.6825  skill -0.011 z -1.1     games n=  45  LL 0.7163 vs 0.6559  skill -0.092 z -2.0
Wk 13  props n= 598  LL 0.7147 vs 0.6938  skill -0.030 z -2.5     games n=  39  LL 0.7492 vs 0.7035  skill -0.065 z -1.5
Wk 14  props n= 683  LL 0.7072 vs 0.6748  skill -0.048 z -4.0     games n=  45  LL 0.6465 vs 0.6353  skill -0.018 z -0.7
Wk 15  props n= 718  LL 0.7041 vs 0.6835  skill -0.030 z -2.6     games n=  46  LL 0.7155 vs 0.7008  skill -0.021 z -0.7
Wk 16  props n=  81  LL 0.7290 vs 0.6887  skill -0.058 z -1.6     games n=   6  LL 0.6965 vs 0.5908  skill -0.179 z -2.1
```

## How to read this

- A model change ships only if it moves **skill** up on the markets it touches, over enough bets. **z** is the log-loss gap divided by its standard error on the same bets: 2 or more (either way) is a real difference, under 2 is noise. Below 30 bets the verdict says too few.
- CLV is the fast signal for game lines. For props it is weak (low limits let one bet push the line), so props lean on skill, calibration and units by market and side.
- Open vs. close units show what betting when Vault grades is worth versus waiting.

---
_Auto-generated by `scripts/build_model_scoreboard.py` off the settlement tape; refreshes with each settle._
