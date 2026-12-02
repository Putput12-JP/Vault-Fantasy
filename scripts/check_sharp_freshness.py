#!/usr/bin/env python3
"""Fail visibly when Sharp Money data stops updating.

  python3 scripts/check_sharp_freshness.py history   # newest "sharp ledgers:" snapshot commit must be under 36 hours old
  python3 scripts/check_sharp_freshness.py data      # live sharp-data must be inside the allowed gap for the time of day

history mode uses the real snapshot time: the committer time of the newest commit on origin/sharp-history whose subject
starts with "sharp ledgers:" (git log -1 --format=%ct --grep='^sharp ledgers:'). The tip is not enough because other jobs
commit "pm ledger: ..." to that branch, and the "updated" inside v2_plays.json is the age of the captured data, not of the
snapshot. The caller fetches the last 4 days of history first; no such commit in that window is a failure.

data mode reads v2_plays.json from origin/sharp-data (fetched first) and looks at its "updated" (unix seconds).

Exit 0 when fresh, 1 when stale or unreadable. A GitHub ::error:: line says what to check, and a short
markdown summary goes to $GITHUB_STEP_SUMMARY when that is set.

The live gap matches the page notice (sharp-money/v2-pages.js maxGapHours): the refresh job runs 9 AM to 11 PM
Central plus 6:00 AM, so 2 hours between 9:40 AM and 11:30 PM Central and 8 hours overnight.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

CT = ZoneInfo('America/Chicago')
HISTORY_LIMIT_H = 36
BRANCH = {'history': 'sharp-history', 'data': 'sharp-data'}


def max_gap_hours(now_ts):
    """Allowed age of the live data at this moment: 2 h from 9:40 AM to 11:30 PM Central, 8 h overnight."""
    t = datetime.fromtimestamp(now_ts, timezone.utc).astimezone(CT)
    m = t.hour * 60 + t.minute
    return 2 if 9 * 60 + 40 <= m < 23 * 60 + 30 else 8


def age_hours(updated, now_ts):
    """Age in hours, or None when updated is not a usable unix-seconds number."""
    if isinstance(updated, bool) or not isinstance(updated, (int, float)) or updated != updated or updated in (float('inf'), float('-inf')):
        return None
    return (now_ts - updated) / 3600.0


def check(mode, updated, now_ts):
    """Returns (ok, message). message is the plain-words line for the log and the summary."""
    limit = HISTORY_LIMIT_H if mode == 'history' else max_gap_hours(now_ts)
    age = age_hours(updated, now_ts)
    if age is None:
        return False, '%s has no usable %s time.' % (*(('the snapshot commit', 'commit') if mode == 'history' else ('v2_plays.json on sharp-data', '"updated"')),)
    if mode == 'history':
        when = datetime.fromtimestamp(updated, timezone.utc).astimezone(CT).strftime('%a %b %-d %-I:%M %p CT')
        if age <= limit:
            return True, 'Fresh: the newest sharp ledgers snapshot was %.1f hours ago (%s), limit %g.' % (age, when, limit)
        return False, ('the newest sharp ledgers snapshot is %.0f hours old (%s), the limit is %d. '
                       'Check the "Snapshot Sharp Money ledgers" workflow.' % (age, when, limit))
    when = datetime.fromtimestamp(updated, timezone.utc).astimezone(CT).strftime('%a %b %-d %-I:%M %p CT')
    if age <= limit:
        return True, 'Fresh: v2_plays.json on sharp-data updated %.1f hours ago (%s), limit %g.' % (age, when, limit)
    return False, ('the live Sharp Money data stopped updating: v2_plays.json on sharp-data is %.1f hours old (%s), the limit right now is %g. '
                   'Check the "Update Sharp Money" workflow.' % (age, when, limit))


def _git(args):
    p = subprocess.run(['git', *args], capture_output=True, text=True)
    return p.stdout if p.returncode == 0 else None


def read_updated(mode, reader=None):
    """Returns (unix seconds or None, problem or None).

    data: the "updated" in v2_plays.json on origin/sharp-data. reader(ref) returns the file text or None.
    history: committer time of the newest "sharp ledgers:" commit on origin/sharp-history. reader(args) runs
    git log with those args and returns stdout, or None when git failed.
    """
    reader = reader or (_git if mode == 'history' else lambda r: _git(['show', r]))
    if mode == 'history':
        out = reader(['log', '-1', '--format=%ct', '--grep=^sharp ledgers:', 'origin/sharp-history'])
        if out is None:
            return None, 'could not read origin/sharp-history (the branch was not fetched).'
        out = out.strip()
        if not out:
            return None, 'no sharp ledgers snapshot in the last 4 days.'
        try:
            return int(out), None
        except ValueError:
            return None, 'the newest sharp ledgers commit has an unreadable time.'
    raw = reader('origin/sharp-data:v2_plays.json')
    if raw is None:
        return None, 'v2_plays.json is missing on origin/sharp-data (or the branch was not fetched).'
    try:
        return json.loads(raw).get('updated'), None
    except (ValueError, AttributeError):
        return None, 'v2_plays.json on origin/sharp-data is not valid JSON.'


def summary(mode, ok, message):
    path = os.environ.get('GITHUB_STEP_SUMMARY')
    if not path:
        return
    title = {'history': 'Sharp Money history snapshot', 'data': 'Sharp Money live data'}[mode]
    with open(path, 'a') as f:
        f.write('### %s: %s\n\n%s\n\n' % (title, 'fresh' if ok else 'STALE', message[0].upper() + message[1:]))


def run(mode, now_ts=None, reader=None):
    now_ts = time.time() if now_ts is None else now_ts
    updated, problem = read_updated(mode, reader)
    if problem:
        ok, message = False, problem
    else:
        ok, message = check(mode, updated, now_ts)
    print(message if ok else '::error::' + message)
    summary(mode, ok, message)
    return 0 if ok else 1


def main(argv):
    if len(argv) != 2 or argv[1] not in BRANCH:
        sys.stderr.write('usage: check_sharp_freshness.py history|data\n')
        return 2
    return run(argv[1])


if __name__ == '__main__':
    sys.exit(main(sys.argv))
