#!/usr/bin/env python3
"""
Daily per-minute rates for the extra prop markets (steals, blocks, turnovers, shots, free throws, 3-point attempts, offensive and
defensive rebounds, fouls), through the last finished game.

prop_model_extra.json holds the rates as of the day the model was built (2026-10-07), so rookies had none and every veteran's was frozen
at last season's. This walks the last four seasons of box scores with the builder's own recurrence (build_prop_model_extra.final_rates)
and writes only the rates. The variance fits, the scorecard and the NO-GO verdicts stay in prop_model_extra.json, untouched: these
markets are shown, never a gated bet. Tested on this season's games before it was wired: docs/extra-rates-refresh.md.

A player with no NBA minutes in those seasons gets no rate (the page shows a dash). render_app.py reads this file over the built rates.

  python3 nba/scripts/refresh_extra_rates.py        # after fetch_hoopr.py and fetch_espn_box.py
Writes nba/data/extra_rates.json
"""
import datetime as dt, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nba_common as C
import build_prop_model_extra as X

OUT = os.path.join(C.HERE, '..', 'data', 'extra_rates.json')
SEASONS = 4               # what the daily job downloads, and what the test scored


def seasons_on_disk():
    s = sorted(int(m.group(1)) for f in os.listdir(os.path.join(C.RAW, 'hoopr')) if (m := re.fullmatch(r'player_box_(\d{4})\.csv', f)))
    return s[-SEASONS:]


def build(seasons):
    box = C.player_games(seasons)
    done = [g for g in C.games(seasons) if box.get(g['game_id'])]
    return {'generated': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), 'seasons': seasons,
            'through': done[-1]['tip_et'].strftime('%Y-%m-%d'), 'rates': X.final_rates(box, seasons)}


def main():
    new = build(seasons_on_disk())
    old = json.load(open(OUT)) if os.path.exists(OUT) else None
    if old and new['through'] < old['through']:
        print(f"box scores only reach {new['through']}, the stored rates reach {old['through']}: keeping the stored file")
        return
    if old and all(old[k] == new[k] for k in ('seasons', 'through', 'rates')):
        print('no new games; extra rates unchanged')
        return
    json.dump(new, open(OUT, 'w'), separators=(',', ':'))
    print(f"extra rates: {len(new['rates'])} players, seasons {new['seasons']}, through {new['through']} -> data/extra_rates.json")


if __name__ == '__main__':
    main()
