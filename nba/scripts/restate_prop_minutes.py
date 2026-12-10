#!/usr/bin/env python3
"""Restated prop history (docs/prop-minutes-fix.md). The stored lean rows (leans/<day>.json) were priced on the old minutes. data/prop_minutes_restated.json
holds, for every row the cap 3.0 + stretch changed, the re-priced [min, mu, sd, p, side] (made by replay_prop_minutes.py --stretch --export). apply() lays
them over the loaded days, so build_prop_signals.py and build_prop_grades.py (and so the Track Record) rebuild the whole season on the capped minutes.
A row whose side flipped loses its stored price (never inferred), so its units are left out; its hit rate is scored on the new side.
Rows with no entry (days after the file's 'through', and every row logged by the new model) are untouched. Set VAULT_NO_RESTATE=1 to read the raw stored rows."""
import json, os
FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'prop_minutes_restated.json')


def key(ix, r):
    return f"{r[ix['game']]}|{r[ix['pid']]}|{r[ix['stat']]}|{r[ix['line']]}|{r[ix['clock']]}"


def apply(days):
    if os.environ.get('VAULT_NO_RESTATE') or not os.path.exists(FILE):
        return days
    adj = json.load(open(FILE))['days']
    for day, d in days.items():
        a = adj.get(day)
        if not a:
            continue
        ix = {c: i for i, c in enumerate(d['cols'])}
        for r in d['rows']:
            v = a.get(key(ix, r))
            if v is None:
                continue
            r[ix['min']], r[ix['mu']], r[ix['sd']], r[ix['p']] = v[0], v[1], v[2], v[3]
            if v[4] != r[ix['side']]:
                r[ix['side']] = v[4]; r[ix['price']] = None; r[ix['book']] = None; r[ix['units']] = None
                y, ln = r[ix['y']], r[ix['line']]
                if r[ix['res']] != 'V' and y is not None:
                    r[ix['res']] = 'P' if y == ln else ('W' if (y > ln) == (v[4] == 'O') else 'L')
    return days


def meta():
    """{'n', 'through', 'mode', 'cap'} of the restatement laid over the stored rows, or None; written into prop_signals.json and prop_grades.json for the page note."""
    if os.environ.get('VAULT_NO_RESTATE') or not os.path.exists(FILE):
        return None
    j = json.load(open(FILE))
    return {'n': j['n'], 'through': j['through'], 'mode': j.get('mode', 'cap'), 'cap': j.get('cap')}
