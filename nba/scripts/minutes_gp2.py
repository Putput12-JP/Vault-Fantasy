#!/usr/bin/env python3
"""
GP2 shadow minutes (docs/minutes-gp2.md): the minutes GBM of minutes_gbm.py plus two features known about 30 minutes before tip, from the
confirmed lineup: start_tonight (1 if on his team's confirmed five) and starters_known (1 when the lineup is posted). Before the lineup is
posted both are missing, and the trees send a missing value the way LightGBM learned to ('dl' = default left), so the pre-lineup pass is still scored.
Never priced. Stdlib only; the model file data/minutes_gp2_model.json is written by export_minutes_gp2.py, which proves parity with LightGBM.
"""
import json, os
import minutes_gbm as MG

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(HERE, '..', 'data', 'minutes_gp2_model.json')
NAN = float('nan')
COLS = MG.COLS + ['start_tonight', 'starters_known']
_MODEL = None


def load_model(path=MODEL_PATH):
    global _MODEL
    if _MODEL is None and os.path.exists(path):
        _MODEL = json.load(open(path))
        assert _MODEL['features'] == COLS, 'minutes_gp2_model.json was exported with different features'
    return _MODEL


def lineup_features(aid, five):
    """(start_tonight, starters_known) for a player given his team's posted five (a collection of ids) or None."""
    if not five:
        return [NAN, NAN]
    return [1.0 if aid in five else 0.0, 1.0]


def predict(x, model=None):
    model = model or load_model()
    if not model:
        return None
    s = 0.0
    for tr in model['trees']:
        i = 0
        f, t, l, r, dl = tr['f'], tr['t'], tr['l'], tr['r'], tr['dl']
        while f[i] >= 0:
            v = x[f[i]]
            i = (l[i] if dl[i] else r[i]) if v != v else (l[i] if v <= t[i] else r[i])
        s += tr['v'][i]
    return s


# Questionable play rate (docs/minutes-gp2-qrate.md, forward-only shadow registered by owner decision 2026-11-30): pooled raw rates, both seasons,
# 311 starter rows and 274 other rows. Frozen: no shrinkage, no refit.
Q_RATE = {'starter': 0.598, 'other': 0.420}


def q_plays(status, st_rate, p):
    """Q's P(plays): the frozen role rate for a Questionable player (starter-rate st_rate >= 0.5 is a starter), else None (the shadow only scores Questionable rows)."""
    if status != 'Questionable':
        return None
    return Q_RATE['starter'] if st_rate is not None and st_rate >= 0.5 else Q_RATE['other']
