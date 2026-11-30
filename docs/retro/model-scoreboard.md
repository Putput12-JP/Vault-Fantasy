# Model scoreboard: Vault vs. the market

_Week 1 of the model-upgrade plan. Every number compares Vault's probability with the market's no-vig probability for the SAME bet (same line, same result). Log-loss: lower is better. **Skill** = 1 − Vault/market log-loss: above 0 means Vault knew something the market didn't. No-vig = power method._

## Props

```
market        at the CLOSE                                        at the OPEN                                         verdict (close)
all           n=7175  LL 0.7007 vs 0.6863  skill -0.021 z -5.8    n=6594  LL 0.6987 vs 0.6872  skill -0.017 z -4.5    market better than Vault
pass_att      n= 272  LL 0.7122 vs 0.6906  skill -0.031 z -1.9    n= 276  LL 0.7139 vs 0.6945  skill -0.028 z -1.6    level with the market (within noise)
pass_cmp      n= 291  LL 0.7071 vs 0.6899  skill -0.025 z -1.7    n= 290  LL 0.7037 vs 0.6867  skill -0.025 z -1.6    level with the market (within noise)
pass_td       n= 330  LL 0.6631 vs 0.6678  skill +0.007 z +0.5    n= 335  LL 0.6727 vs 0.6787  skill +0.009 z +0.6    level with the market (within noise)
pass_yd       n= 303  LL 0.7143 vs 0.6909  skill -0.034 z -2.1    n= 302  LL 0.7145 vs 0.6923  skill -0.032 z -1.9    market better than Vault
rec           n=2087  LL 0.6900 vs 0.6749  skill -0.022 z -3.4    n=2150  LL 0.6901 vs 0.6793  skill -0.016 z -2.5    market better than Vault
rec_yd        n=2173  LL 0.7008 vs 0.6923  skill -0.012 z -2.0    n=1685  LL 0.6988 vs 0.6919  skill -0.010 z -1.6    market better than Vault
rush_att      n= 875  LL 0.7079 vs 0.6942  skill -0.020 z -1.9    n= 851  LL 0.6974 vs 0.6904  skill -0.010 z -1.0    level with the market (within noise)
rush_yd       n= 844  LL 0.7233 vs 0.6939  skill -0.042 z -3.1    n= 705  LL 0.7240 vs 0.6951  skill -0.042 z -2.8    market better than Vault
```

### 0.5 lines: market vs. result (capture watch)

_0.5 lines were excluded until the price capture was fixed; this checks they stay clean. |z| of 3+ means the banked prices are coming from another line again._

```
market            n  market P(over)  over rate      z
all             807             52%        57%   +3.1
pass_int        348             50%        53%   +1.4
pass_td          60             63%        58%   -0.8
rec             293             55%        64%   +3.0
rec_yd           75             41%        51%   +1.7
rush_yd          29             45%        45%   -0.1
```

### Props: line value and units on Vault's side

```
market         beat close  avg CLV    open: win   units    close: win   units
all                   58%   +0.1pp        53%   -175.1u         51%   -282.7u
pass_att              65%   +0.3pp        52%     -0.4u         52%     -4.3u
pass_cmp              61%   +0.2pp        48%    -28.7u         48%    -28.2u
pass_td               49%   -0.0pp        56%    -18.2u         55%    -19.9u
pass_yd               56%   +0.1pp        50%    -19.9u         50%    -21.4u
rec                   58%   +0.1pp        56%    +17.5u         54%     +1.2u
rec_yd                57%   -0.1pp        51%    -51.0u         51%    -71.1u
rush_att              61%   +0.4pp        52%    -16.9u         50%    -40.3u
rush_yd               59%   +0.1pp        49%    -52.6u         48%    -83.2u
```

## Game markets (at the close)

```
games   n= 489  LL 0.6928 vs 0.6691  skill -0.035 z -3.1    market better than Vault                 beat close   28%  units  -40.6u
ml      n= 144  LL 0.6263 vs 0.6111  skill -0.025 z -1.1    level with the market (within noise)     beat close   43%  units   -6.8u
spread  n= 170  LL 0.7199 vs 0.6940  skill -0.037 z -2.2    market better than Vault                 beat close   24%  units  -21.1u
total   n= 175  LL 0.7212 vs 0.6926  skill -0.041 z -2.0    market better than Vault                 beat close   21%  units  -12.7u
```

## News triggers (plan Week 3)

_Does fresh role news beat what the market already priced? Pre-game info only: a usage or snap-share jump or drop in the player's last game, or his position's top teammate not playing. **Go** only if Vault's big disagreements that agree with the news beat the ones without news._

```
trigger                   OPEN: over hit vs market said     CLOSE: over hit vs market said
mixed                     n= 328  44.8% vs  49.1%           n= 372  43.8% vs  49.2%
no news                   n=2842  50.0% vs  49.4%           n=3101  50.4% vs  49.4%
usage down                n= 911  48.9% vs  49.5%           n=1019  49.6% vs  49.2%
usage up / teammate out   n=3670  48.4% vs  49.6%           n=3920  48.2% vs  49.6%

Vault vs market disagreements of 8+ pts (close):
  against the news         n=1051  Vault's side won 528-523  skill -0.063 z -4.3
  agrees with the news     n= 628  Vault's side won 337-291  skill -0.008 z -0.4
  no news                  n=1035  Vault's side won 527-508  skill -0.042 z -2.9
```

## Sharp-book lead: does Pinnacle move first?

_When Pinnacle's no-vig line sat half a point or more off the recreational books 3+ hours out, did those books move toward it by kickoff? FanDuel is the control: an off-the-pack book gets pulled back toward the pack whoever it is, so Pinnacle only counts as sharp if it clearly beats FanDuel. Weeks 1-3 are replayed from the saved odds feed; later weeks are logged live._

```
spread  Pinnacle    n= 89  toward  55 / away  21  avg move toward +0.36 pts ±0.10
spread  FanDuel     n=100  toward  57 / away  30  avg move toward +0.09 pts ±0.15
        -> NO-GO: not ahead of the control (+0.27 pts, z +1.5)
total   Pinnacle    n= 46  toward  27 / away  16  avg move toward +0.21 pts ±0.15
total   FanDuel     n= 73  toward  45 / away  22  avg move toward +0.44 pts ±0.18
        -> too few games (46 of 50)
props   Pinnacle    n=346  toward 182 / away  30  net share toward +0.44 ±0.05
props   FanDuel     n=102  toward  50 / away  11  net share toward +0.38 ±0.09
props   DraftKings  n= 46  toward  16 / away   8  net share toward +0.17 ±0.14
        -> NO-GO: not ahead of the controls (+0.06, z +0.6)
```

## Signals: Kalshi, Polymarket sharp accounts, withheld props

_Logged live before kickoff, graded here. Context only until a row says GO (50+ bets and the side winning 2+ standard errors more often than its price said)._

```
Kalshi vs books (5+ pts apart)     n= 58  side won  34, price said   28.3  -> no edge yet (z +1.5)
  all Kalshi-priced lines: n=2003  log-loss Kalshi 0.6831  books 0.6847
Vault vs Kalshi (10+ pts, Kalshi)  n=174  side won  80, price said   93.3  -> no edge yet (z -2.0)
PM sharp $25k+ (all)               n= 33  side won  22, price said   16.3  -> tracking (33 of 50)
PM sharp vs crowd disagree         n=  8  side won   5, price said    3.3  -> tracking (8 of 50)
PM sharp with crowd                n= 16  side won  12, price said    8.9  -> tracking (16 of 50)
Withheld props (teammate out)      lines=1042  model lean won 547  overs hit 509  | would-be plays 8-12 -4.2u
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
Wk 12    606      67-53 +13.3u    68-52 +13.1u         3-2 +0.4u       3-2 +0.1u
all     6122    645-595 +51.1u  642-598 +19.9u       73-67 +7.7u     73-67 +4.8u
log-loss at the open, same 6122 props: market 0.6868  live model 0.6969  anchored 0.6861
```

## Timing: Best Bets by how early they posted (plan Weeks 3-4)

_Every Best Bets play (the locked card plus the background log), graded at the line and price it posted with, then re-priced at the close. If posting early is where the value is, the gap between the two should be widest in the earliest rows._

```
posted                 record  units posted  units at close  beat close
3+ days before          19-14         +4.8u           +2.4u       17/31
1-3 days before         22-17         +6.6u           +6.4u       10/38
6-24 hours before       15-16         -1.0u           -2.1u       12/29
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
Wk 12  props n= 637  LL 0.6926 vs 0.6830  skill -0.014 z -1.3     games n=  42  LL 0.7117 vs 0.6471  skill -0.100 z -2.0
```

## How to read this

- A model change ships only if it moves **skill** up on the markets it touches, over enough bets. **z** is the log-loss gap divided by its standard error on the same bets: 2 or more (either way) is a real difference, under 2 is noise. Below 30 bets the verdict says too few.
- CLV is the fast signal for game lines. For props it is weak (low limits let one bet push the line), so props lean on skill, calibration and units by market and side.
- Open vs. close units show what betting when Vault grades is worth versus waiting.

---
_Auto-generated by `scripts/build_model_scoreboard.py` off the settlement tape; refreshes with each settle._
