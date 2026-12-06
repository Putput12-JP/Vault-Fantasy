# Model scoreboard: Vault vs. the market

_Week 1 of the model-upgrade plan. Every number compares Vault's probability with the market's no-vig probability for the SAME bet (same line, same result). Log-loss: lower is better. **Skill** = 1 − Vault/market log-loss: above 0 means Vault knew something the market didn't. No-vig = power method._

## Props

```
market        at the CLOSE                                        at the OPEN                                         verdict (close)
all           n=7383  LL 0.7000 vs 0.6862  skill -0.020 z -5.7    n=6786  LL 0.6979 vs 0.6871  skill -0.016 z -4.3    market better than Vault
pass_att      n= 281  LL 0.7111 vs 0.6903  skill -0.030 z -1.9    n= 285  LL 0.7118 vs 0.6942  skill -0.025 z -1.5    level with the market (within noise)
pass_cmp      n= 300  LL 0.7070 vs 0.6896  skill -0.025 z -1.8    n= 297  LL 0.7025 vs 0.6856  skill -0.025 z -1.6    level with the market (within noise)
pass_td       n= 339  LL 0.6638 vs 0.6691  skill +0.008 z +0.5    n= 344  LL 0.6731 vs 0.6795  skill +0.009 z +0.7    level with the market (within noise)
pass_yd       n= 312  LL 0.7162 vs 0.6909  skill -0.036 z -2.2    n= 310  LL 0.7160 vs 0.6923  skill -0.034 z -2.1    market better than Vault
rec           n=2149  LL 0.6898 vs 0.6744  skill -0.023 z -3.5    n=2215  LL 0.6899 vs 0.6789  skill -0.016 z -2.5    market better than Vault
rec_yd        n=2238  LL 0.7007 vs 0.6922  skill -0.012 z -2.1    n=1735  LL 0.6985 vs 0.6919  skill -0.009 z -1.5    market better than Vault
rush_att      n= 898  LL 0.7063 vs 0.6943  skill -0.017 z -1.7    n= 875  LL 0.6966 vs 0.6906  skill -0.009 z -0.8    level with the market (within noise)
rush_yd       n= 866  LL 0.7191 vs 0.6942  skill -0.036 z -2.6    n= 725  LL 0.7195 vs 0.6954  skill -0.035 z -2.4    market better than Vault
```

### 0.5 lines: market vs. result (capture watch)

_0.5 lines were excluded until the price capture was fixed; this checks they stay clean. |z| of 3+ means the banked prices are coming from another line again._

```
market            n  market P(over)  over rate      z
all             830             52%        57%   +2.9
pass_int        357             49%        53%   +1.3
pass_td          60             63%        58%   -0.8
rec             302             55%        63%   +2.8
rec_yd           79             41%        51%   +1.8
rush_yd          30             45%        47%   +0.2
```

### Props: line value and units on Vault's side

```
market         beat close  avg CLV    open: win   units    close: win   units
all                   58%   +0.1pp        53%   -152.9u         52%   -255.1u
pass_att              65%   +0.3pp        53%     +1.8u         52%     -1.8u
pass_cmp              60%   +0.2pp        48%    -28.6u         48%    -25.7u
pass_td               50%   +0.1pp        56%    -18.6u         55%    -20.7u
pass_yd               57%   +0.1pp        50%    -22.3u         50%    -22.8u
rec                   58%   +0.1pp        56%    +23.0u         54%     +7.6u
rec_yd                57%   -0.1pp        52%    -46.0u         51%    -60.3u
rush_att              60%   +0.4pp        52%    -12.4u         50%    -34.6u
rush_yd               59%   +0.1pp        49%    -51.1u         48%    -85.5u
```

## Game markets (at the close)

```
games   n= 502  LL 0.6940 vs 0.6709  skill -0.034 z -3.1    market better than Vault                 beat close   29%  units  -42.2u
ml      n= 147  LL 0.6329 vs 0.6171  skill -0.026 z -1.2    level with the market (within noise)     beat close   44%  units   -9.8u
spread  n= 175  LL 0.7208 vs 0.6939  skill -0.039 z -2.4    market better than Vault                 beat close   25%  units  -22.3u
total   n= 180  LL 0.7179 vs 0.6925  skill -0.037 z -1.8    level with the market (within noise)     beat close   21%  units  -10.1u
```

## News triggers (plan Week 3)

_Does fresh role news beat what the market already priced? Pre-game info only: a usage or snap-share jump or drop in the player's last game, or his position's top teammate not playing. **Go** only if Vault's big disagreements that agree with the news beat the ones without news._

```
trigger                   OPEN: over hit vs market said     CLOSE: over hit vs market said
mixed                     n= 346  45.4% vs  49.2%           n= 389  44.5% vs  49.3%
no news                   n=2817  49.2% vs  49.3%           n=3077  49.4% vs  49.3%
usage down                n= 938  48.4% vs  49.5%           n=1053  49.3% vs  49.1%
usage up / teammate out   n=3877  49.1% vs  49.6%           n=4136  49.0% vs  49.6%

Vault vs market disagreements of 8+ pts (close):
  against the news         n=1101  Vault's side won 555-546  skill -0.059 z -4.2
  agrees with the news     n= 655  Vault's side won 352-303  skill -0.008 z -0.5
  no news                  n=1033  Vault's side won 530-503  skill -0.038 z -2.7
```

## Sharp-book lead: does Pinnacle move first?

_When Pinnacle's no-vig line sat half a point or more off the recreational books 3+ hours out, did those books move toward it by kickoff? FanDuel is the control: an off-the-pack book gets pulled back toward the pack whoever it is, so Pinnacle only counts as sharp if it clearly beats FanDuel. Weeks 1-3 are replayed from the saved odds feed; later weeks are logged live._

```
spread  Pinnacle    n= 89  toward  55 / away  21  avg move toward +0.36 pts ±0.10
spread  FanDuel     n=109  toward  62 / away  34  avg move toward +0.10 pts ±0.14
        -> NO-GO: not ahead of the control (+0.26 pts, z +1.5)
total   Pinnacle    n= 46  toward  27 / away  16  avg move toward +0.21 pts ±0.15
total   FanDuel     n= 83  toward  51 / away  25  avg move toward +0.40 pts ±0.19
        -> too few games (46 of 50)
props   Pinnacle    n=394  toward 211 / away  36  net share toward +0.44 ±0.04
props   FanDuel     n=113  toward  57 / away  11  net share toward +0.41 ±0.09
props   DraftKings  n= 47  toward  17 / away   8  net share toward +0.19 ±0.14
        -> NO-GO: not ahead of the controls (+0.04, z +0.4)
```

## Signals: Kalshi, Polymarket sharp accounts, withheld props

_Logged live before kickoff, graded here. Context only until a row says GO (50+ bets and the side winning 2+ standard errors more often than its price said)._

```
Kalshi vs books (5+ pts apart)     n= 59  side won  34, price said   28.8  -> no edge yet (z +1.4)
  all Kalshi-priced lines: n=2108  log-loss Kalshi 0.6826  books 0.6839
Vault vs Kalshi (10+ pts, Kalshi)  n=174  side won  80, price said   93.3  -> no edge yet (z -2.0)
PM sharp $25k+ (all)               n= 33  side won  22, price said   16.3  -> tracking (33 of 50)
PM sharp vs crowd disagree         n=  8  side won   5, price said    3.3  -> tracking (8 of 50)
PM sharp with crowd                n= 16  side won  12, price said    8.9  -> tracking (16 of 50)
Withheld props (teammate out)      lines=1061  model lean won 565  overs hit 511  | would-be plays 8-12 -4.2u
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
Wk 13    159       23-16 +6.2u     25-14 +8.2u         1-5 -4.1u       1-5 -4.1u
all     6314    680-617 +62.7u  679-618 +33.0u       75-73 +3.7u     75-73 +0.8u
log-loss at the open, same 6314 props: market 0.6867  live model 0.6961  anchored 0.6858
```

## Timing: Best Bets by how early they posted (plan Weeks 3-4)

_Every Best Bets play (the locked card plus the background log), graded at the line and price it posted with, then re-priced at the close. If posting early is where the value is, the gap between the two should be widest in the earliest rows._

```
posted                 record  units posted  units at close  beat close
3+ days before          19-15         +3.8u           +2.4u       17/31
1-3 days before         24-18         +7.7u           +7.4u       12/41
6-24 hours before       16-17         -0.9u           -2.1u       13/31
under 6 hours           26-14        +10.2u           +6.2u        8/33
```

- Spread/total market = no-vig closing price at the number where banked (from Sep 28), else 50/50; Vault's cover chance uses its line and the fitted sd. ML = no-vig closing moneyline.

## By week (props at the close / games at the close)

```
Wk  1  props n= 514  LL 0.7137 vs 0.6891  skill -0.036 z -2.3     games n=  40  LL 0.7261 vs 0.6807  skill -0.067 z -1.6
Wk  2  props n= 553  LL 0.6919 vs 0.6826  skill -0.014 z -0.8     games n=  44  LL 0.7204 vs 0.6851  skill -0.051 z -1.2
Wk  3  props n= 590  LL 0.6974 vs 0.6883  skill -0.013 z -0.9     games n=  43  LL 0.6656 vs 0.6847  skill +0.028 z +0.7
Wk  4  props n= 676  LL 0.7079 vs 0.6950  skill -0.019 z -1.8     games n=  44  LL 0.7001 vs 0.6903  skill -0.014 z -0.4
Wk  5  props n= 597  LL 0.6944 vs 0.6794  skill -0.022 z -1.9     games n=  42  LL 0.6743 vs 0.6863  skill +0.017 z +0.6
Wk  6  props n= 585  LL 0.7006 vs 0.6834  skill -0.025 z -2.0     games n=  37  LL 0.7686 vs 0.7216  skill -0.065 z -2.4
Wk  7  props n= 587  LL 0.6877 vs 0.6835  skill -0.006 z -0.5     games n=  41  LL 0.7075 vs 0.6723  skill -0.052 z -1.3
Wk  8  props n= 608  LL 0.7138 vs 0.6850  skill -0.042 z -3.4     games n=  38  LL 0.6597 vs 0.6433  skill -0.025 z -0.9
Wk  9  props n= 624  LL 0.6999 vs 0.6856  skill -0.021 z -1.9     games n=  42  LL 0.6492 vs 0.6208  skill -0.046 z -1.5
Wk 10  props n= 622  LL 0.7036 vs 0.6937  skill -0.014 z -1.3     games n=  41  LL 0.6281 vs 0.6524  skill +0.037 z +1.0
Wk 11  props n= 582  LL 0.7047 vs 0.6860  skill -0.027 z -2.5     games n=  35  LL 0.7111 vs 0.6423  skill -0.107 z -2.4
Wk 12  props n= 670  LL 0.6882 vs 0.6823  skill -0.009 z -0.8     games n=  45  LL 0.7168 vs 0.6559  skill -0.093 z -2.0
Wk 13  props n= 175  LL 0.6891 vs 0.6850  skill -0.006 z -0.3     games n=  10  LL 0.7238 vs 0.7268  skill +0.004 z +0.1
```

## How to read this

- A model change ships only if it moves **skill** up on the markets it touches, over enough bets. **z** is the log-loss gap divided by its standard error on the same bets: 2 or more (either way) is a real difference, under 2 is noise. Below 30 bets the verdict says too few.
- CLV is the fast signal for game lines. For props it is weak (low limits let one bet push the line), so props lean on skill, calibration and units by market and side.
- Open vs. close units show what betting when Vault grades is worth versus waiting.

---
_Auto-generated by `scripts/build_model_scoreboard.py` off the settlement tape; refreshes with each settle._
