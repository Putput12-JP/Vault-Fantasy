# Model scoreboard: Vault vs. the market

_Week 1 of the model-upgrade plan. Every number compares Vault's probability with the market's no-vig probability for the SAME bet (same line, same result). Log-loss: lower is better. **Skill** = 1 − Vault/market log-loss: above 0 means Vault knew something the market didn't. No-vig = power method._

## Props

```
market        at the CLOSE                                        at the OPEN                                         verdict (close)
all           n=7614  LL 0.7005 vs 0.6865  skill -0.020 z -5.8    n=7006  LL 0.6986 vs 0.6876  skill -0.016 z -4.5    market better than Vault
pass_att      n= 291  LL 0.7102 vs 0.6901  skill -0.029 z -1.9    n= 295  LL 0.7116 vs 0.6947  skill -0.024 z -1.4    level with the market (within noise)
pass_cmp      n= 309  LL 0.7087 vs 0.6893  skill -0.028 z -2.0    n= 306  LL 0.7034 vs 0.6860  skill -0.025 z -1.7    level with the market (within noise)
pass_td       n= 347  LL 0.6686 vs 0.6730  skill +0.007 z +0.5    n= 354  LL 0.6776 vs 0.6830  skill +0.008 z +0.6    level with the market (within noise)
pass_yd       n= 322  LL 0.7141 vs 0.6909  skill -0.034 z -2.1    n= 318  LL 0.7164 vs 0.6923  skill -0.035 z -2.2    market better than Vault
rec           n=2210  LL 0.6896 vs 0.6748  skill -0.022 z -3.4    n=2286  LL 0.6898 vs 0.6792  skill -0.015 z -2.5    market better than Vault
rec_yd        n=2308  LL 0.7006 vs 0.6922  skill -0.012 z -2.1    n=1788  LL 0.6988 vs 0.6919  skill -0.010 z -1.6    market better than Vault
rush_att      n= 929  LL 0.7077 vs 0.6943  skill -0.019 z -1.9    n= 907  LL 0.6983 vs 0.6918  skill -0.009 z -0.9    level with the market (within noise)
rush_yd       n= 898  LL 0.7213 vs 0.6943  skill -0.039 z -2.9    n= 752  LL 0.7207 vs 0.6955  skill -0.036 z -2.5    market better than Vault
```

### 0.5 lines: market vs. result (capture watch)

_0.5 lines were excluded until the price capture was fixed; this checks they stay clean. |z| of 3+ means the banked prices are coming from another line again._

```
market            n  market P(over)  over rate      z
all             855             52%        57%   +3.0
pass_int        368             50%        53%   +1.2
pass_td          62             63%        60%   -0.5
rec             311             55%        63%   +3.0
rec_yd           82             41%        50%   +1.7
rush_yd          30             45%        47%   +0.2
```

### Props: line value and units on Vault's side

```
market         beat close  avg CLV    open: win   units    close: win   units
all                   58%   +0.1pp        53%   -168.2u         52%   -271.9u
pass_att              66%   +0.3pp        52%     -0.4u         52%     -4.3u
pass_cmp              59%   +0.2pp        48%    -32.8u         48%    -30.1u
pass_td               49%   +0.1pp        56%    -21.5u         55%    -23.2u
pass_yd               56%   +0.1pp        49%    -24.6u         50%    -21.5u
rec                   58%   +0.1pp        56%    +20.8u         54%     +1.9u
rec_yd                57%   -0.1pp        52%    -45.1u         51%    -60.6u
rush_att              60%   +0.4pp        52%    -16.9u         50%    -40.7u
rush_yd               59%   +0.1pp        49%    -49.9u         48%    -86.0u
```

## Game markets (at the close)

```
games   n= 520  LL 0.6955 vs 0.6708  skill -0.037 z -3.3    market better than Vault                 beat close   30%  units  -49.7u
ml      n= 153  LL 0.6330 vs 0.6169  skill -0.026 z -1.2    level with the market (within noise)     beat close   44%  units  -13.0u
spread  n= 181  LL 0.7234 vs 0.6941  skill -0.042 z -2.6    market better than Vault                 beat close   26%  units  -26.4u
total   n= 186  LL 0.7197 vs 0.6925  skill -0.039 z -2.0    level with the market (within noise)     beat close   21%  units  -10.4u
```

## News triggers (plan Week 3)

_Does fresh role news beat what the market already priced? Pre-game info only: a usage or snap-share jump or drop in the player's last game, or his position's top teammate not playing. **Go** only if Vault's big disagreements that agree with the news beat the ones without news._

```
trigger                   OPEN: over hit vs market said     CLOSE: over hit vs market said
mixed                     n= 346  45.4% vs  49.2%           n= 389  44.5% vs  49.3%
no news                   n=2962  48.8% vs  49.3%           n=3224  49.2% vs  49.4%
usage down                n= 999  48.2% vs  49.5%           n=1121  49.3% vs  49.1%
usage up / teammate out   n=3937  49.2% vs  49.6%           n=4205  49.1% vs  49.6%

Vault vs market disagreements of 8+ pts (close):
  against the news         n=1127  Vault's side won 565-562  skill -0.061 z -4.4
  agrees with the news     n= 680  Vault's side won 364-316  skill -0.011 z -0.7
  no news                  n=1079  Vault's side won 554-525  skill -0.038 z -2.7
```

## Sharp-book lead: does Pinnacle move first?

_When Pinnacle's no-vig line sat half a point or more off the recreational books 3+ hours out, did those books move toward it by kickoff? FanDuel is the control: an off-the-pack book gets pulled back toward the pack whoever it is, so Pinnacle only counts as sharp if it clearly beats FanDuel. Weeks 1-3 are replayed from the saved odds feed; later weeks are logged live._

```
spread  Pinnacle    n= 89  toward  55 / away  21  avg move toward +0.36 pts ±0.10
spread  FanDuel     n=110  toward  62 / away  35  avg move toward +0.06 pts ±0.15
        -> NO-GO: not ahead of the control (+0.30 pts, z +1.7)
total   Pinnacle    n= 46  toward  27 / away  16  avg move toward +0.21 pts ±0.15
total   FanDuel     n= 84  toward  51 / away  25  avg move toward +0.40 pts ±0.19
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
  all Kalshi-priced lines: n=2200  log-loss Kalshi 0.6829  books 0.6844
Vault vs Kalshi (10+ pts, Kalshi)  n=177  side won  81, price said   95.0  -> no edge yet (z -2.1)
PM sharp $25k+ (all)               n= 34  side won  22, price said   16.7  -> tracking (34 of 50)
PM sharp vs crowd disagree         n=  8  side won   5, price said    3.3  -> tracking (8 of 50)
PM sharp with crowd                n= 17  side won  12, price said    9.3  -> tracking (17 of 50)
Withheld props (teammate out)      lines=1170  model lean won 625  overs hit 565  | would-be plays 9-13 -4.1u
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
Wk 13    379       43-36 +6.5u     46-33 +9.8u         1-8 -7.1u       1-8 -7.1u
all     6534    700-637 +63.0u  700-637 +34.6u       75-76 +0.7u     75-76 -2.2u
log-loss at the open, same 6534 props: market 0.6872  live model 0.6969  anchored 0.6864
```

## Timing: Best Bets by how early they posted (plan Weeks 3-4)

_Every Best Bets play (the locked card plus the background log), graded at the line and price it posted with, then re-priced at the close. If posting early is where the value is, the gap between the two should be widest in the earliest rows._

```
posted                 record  units posted  units at close  beat close
3+ days before          21-16         +4.8u           +3.2u       17/34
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
Wk 13  props n= 406  LL 0.7056 vs 0.6919  skill -0.020 z -1.4     games n=  28  LL 0.7313 vs 0.6889  skill -0.061 z -1.1
```

## How to read this

- A model change ships only if it moves **skill** up on the markets it touches, over enough bets. **z** is the log-loss gap divided by its standard error on the same bets: 2 or more (either way) is a real difference, under 2 is noise. Below 30 bets the verdict says too few.
- CLV is the fast signal for game lines. For props it is weak (low limits let one bet push the line), so props lean on skill, calibration and units by market and side.
- Open vs. close units show what betting when Vault grades is worth versus waiting.

---
_Auto-generated by `scripts/build_model_scoreboard.py` off the settlement tape; refreshes with each settle._
