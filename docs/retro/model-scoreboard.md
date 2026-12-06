# Model scoreboard: Vault vs. the market

_Week 1 of the model-upgrade plan. Every number compares Vault's probability with the market's no-vig probability for the SAME bet (same line, same result). Log-loss: lower is better. **Skill** = 1 − Vault/market log-loss: above 0 means Vault knew something the market didn't. No-vig = power method._

## Props

```
market        at the CLOSE                                        at the OPEN                                         verdict (close)
all           n=7541  LL 0.7006 vs 0.6864  skill -0.021 z -5.9    n=6938  LL 0.6986 vs 0.6874  skill -0.016 z -4.5    market better than Vault
pass_att      n= 289  LL 0.7117 vs 0.6902  skill -0.031 z -2.0    n= 293  LL 0.7133 vs 0.6947  skill -0.027 z -1.6    market better than Vault
pass_cmp      n= 307  LL 0.7085 vs 0.6894  skill -0.028 z -1.9    n= 304  LL 0.7031 vs 0.6861  skill -0.025 z -1.6    level with the market (within noise)
pass_td       n= 345  LL 0.6676 vs 0.6721  skill +0.007 z +0.5    n= 352  LL 0.6767 vs 0.6822  skill +0.008 z +0.6    level with the market (within noise)
pass_yd       n= 320  LL 0.7137 vs 0.6909  skill -0.033 z -2.0    n= 316  LL 0.7156 vs 0.6923  skill -0.034 z -2.1    market better than Vault
rec           n=2187  LL 0.6894 vs 0.6744  skill -0.022 z -3.5    n=2263  LL 0.6897 vs 0.6791  skill -0.016 z -2.5    market better than Vault
rec_yd        n=2285  LL 0.7007 vs 0.6922  skill -0.012 z -2.1    n=1770  LL 0.6987 vs 0.6920  skill -0.010 z -1.5    market better than Vault
rush_att      n= 919  LL 0.7086 vs 0.6940  skill -0.021 z -2.1    n= 897  LL 0.6991 vs 0.6911  skill -0.012 z -1.1    market better than Vault
rush_yd       n= 889  LL 0.7216 vs 0.6944  skill -0.039 z -2.9    n= 743  LL 0.7206 vs 0.6954  skill -0.036 z -2.5    market better than Vault
```

### 0.5 lines: market vs. result (capture watch)

_0.5 lines were excluded until the price capture was fixed; this checks they stay clean. |z| of 3+ means the banked prices are coming from another line again._

```
market            n  market P(over)  over rate      z
all             844             52%        57%   +3.1
pass_int        365             50%        53%   +1.3
pass_td          60             63%        58%   -0.8
rec             308             55%        64%   +3.0
rec_yd           79             41%        51%   +1.8
rush_yd          30             45%        47%   +0.2
```

### Props: line value and units on Vault's side

```
market         beat close  avg CLV    open: win   units    close: win   units
all                   58%   +0.1pp        53%   -176.8u         52%   -285.2u
pass_att              65%   +0.3pp        52%     -2.2u         51%     -6.1u
pass_cmp              59%   +0.2pp        48%    -30.8u         48%    -28.1u
pass_td               50%   +0.1pp        56%    -21.6u         55%    -23.5u
pass_yd               56%   +0.1pp        49%    -24.5u         50%    -21.4u
rec                   58%   +0.1pp        56%    +17.5u         54%     -2.1u
rec_yd                57%   -0.1pp        52%    -46.7u         51%    -65.3u
rush_att              60%   +0.4pp        52%    -19.0u         50%    -42.6u
rush_yd               59%   +0.1pp        49%    -52.2u         47%    -89.3u
```

## Game markets (at the close)

```
games   n= 514  LL 0.6969 vs 0.6710  skill -0.038 z -3.5    market better than Vault                 beat close   29%  units  -52.3u
ml      n= 151  LL 0.6356 vs 0.6175  skill -0.029 z -1.4    level with the market (within noise)     beat close   44%  units  -13.8u
spread  n= 179  LL 0.7227 vs 0.6939  skill -0.042 z -2.6    market better than Vault                 beat close   26%  units  -26.3u
total   n= 184  LL 0.7220 vs 0.6927  skill -0.042 z -2.1    market better than Vault                 beat close   21%  units  -12.2u
```

## News triggers (plan Week 3)

_Does fresh role news beat what the market already priced? Pre-game info only: a usage or snap-share jump or drop in the player's last game, or his position's top teammate not playing. **Go** only if Vault's big disagreements that agree with the news beat the ones without news._

```
trigger                   OPEN: over hit vs market said     CLOSE: over hit vs market said
mixed                     n= 346  45.4% vs  49.2%           n= 389  44.5% vs  49.3%
no news                   n=2911  48.9% vs  49.4%           n=3168  49.4% vs  49.4%
usage down                n= 989  48.1% vs  49.4%           n=1110  49.2% vs  49.1%
usage up / teammate out   n=3913  49.2% vs  49.6%           n=4178  49.0% vs  49.6%

Vault vs market disagreements of 8+ pts (close):
  against the news         n=1123  Vault's side won 564-559  skill -0.060 z -4.3
  agrees with the news     n= 671  Vault's side won 359-312  skill -0.011 z -0.7
  no news                  n=1059  Vault's side won 540-519  skill -0.040 z -2.9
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
Kalshi vs books (5+ pts apart)     n= 61  side won  35, price said   29.8  -> no edge yet (z +1.3)
  all Kalshi-priced lines: n=2172  log-loss Kalshi 0.6827  books 0.6842
Vault vs Kalshi (10+ pts, Kalshi)  n=177  side won  81, price said   95.0  -> no edge yet (z -2.1)
PM sharp $25k+ (all)               n= 34  side won  22, price said   16.7  -> tracking (34 of 50)
PM sharp vs crowd disagree         n=  8  side won   5, price said    3.3  -> tracking (8 of 50)
PM sharp with crowd                n= 17  side won  12, price said    9.3  -> tracking (17 of 50)
Withheld props (teammate out)      lines=1131  model lean won 600  overs hit 548  | would-be plays 9-13 -4.1u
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
Wk 13    311       34-27 +5.8u     36-25 +7.7u         1-6 -5.1u       1-6 -5.1u
all     6466    691-628 +62.3u  690-629 +32.5u       75-74 +2.7u     75-74 -0.2u
log-loss at the open, same 6466 props: market 0.6870  live model 0.6969  anchored 0.6863
```

## Timing: Best Bets by how early they posted (plan Weeks 3-4)

_Every Best Bets play (the locked card plus the background log), graded at the line and price it posted with, then re-priced at the close. If posting early is where the value is, the gap between the two should be widest in the earliest rows._

```
posted                 record  units posted  units at close  beat close
3+ days before          20-16         +3.8u           +2.3u       17/33
1-3 days before         25-18         +8.8u           +8.2u       13/42
6-24 hours before       16-17         -0.9u           -2.1u       13/31
under 6 hours           27-14        +11.3u           +7.4u        8/34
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
Wk 13  props n= 333  LL 0.7087 vs 0.6890  skill -0.029 z -1.9     games n=  22  LL 0.7737 vs 0.6981  skill -0.108 z -2.3
```

## How to read this

- A model change ships only if it moves **skill** up on the markets it touches, over enough bets. **z** is the log-loss gap divided by its standard error on the same bets: 2 or more (either way) is a real difference, under 2 is noise. Below 30 bets the verdict says too few.
- CLV is the fast signal for game lines. For props it is weak (low limits let one bet push the line), so props lean on skill, calibration and units by market and side.
- Open vs. close units show what betting when Vault grades is worth versus waiting.

---
_Auto-generated by `scripts/build_model_scoreboard.py` off the settlement tape; refreshes with each settle._
