"""Live settings the NBA recorder reads on every T-15 lock poll: novig/settings.json on the nba-data branch.

    {"live": true|false, "unit_usd": 5, "t": 1797000000}

Why a file and not the repository variables: a running recorder reads vars/secrets once, when its Record step starts (up to ~5.5 h earlier),
so Turn off live and a new 1u would wait for the next hand-off. This file is fetched fresh before each pass (git fetch on the runner's nba-data
checkout), so a change takes effect at the next lock poll.

The local status server writes it through the owner's signed-in gh (POST /connect live, /unit, /live_off, /disconnect). Fail closed: if the file is
missing, unreadable or says live false, the recorder places no live orders that pass. No key or secret is ever in it.

1u from any device: the Plays tab's 1u box also saves {unit_usd, t} to Firestore botSettings/novig (only the owner's Google account may write it,
firestore.rules). The recorder reads that doc too, and whichever of the two was saved last sets the unit. On/off stays in the file above."""
import base64
import json
import subprocess
import time

PATH = 'novig/settings.json'
FIRESTORE_DOC = 'https://firestore.googleapis.com/v1/projects/vault-fantasy/databases/(default)/documents/botSettings/novig'
BRANCH = 'nba-data'
UNIT_MIN, UNIT_MAX = 1.0, 100.0


def parse_unit(v):
    """A dollar unit from the page, or ValueError."""
    if isinstance(v, bool):
        raise ValueError('invalid_unit')
    try:
        u = round(float(v), 2)
    except (TypeError, ValueError):
        raise ValueError('invalid_unit')
    if not (UNIT_MIN <= u <= UNIT_MAX):
        raise ValueError('invalid_unit')
    return u


def valid(s):
    """The settings dict if well formed, else None."""
    if not isinstance(s, dict) or not isinstance(s.get('live'), bool):
        return None
    try:
        return {'live': s['live'], 'unit_usd': parse_unit(s.get('unit_usd')), 't': int(s.get('t') or 0)}
    except (ValueError, TypeError):
        return None


def read_remote(data_root, run=subprocess.run):
    """Fetch nba-data and read the settings file at the fetched tip. None if missing or unreadable (callers fail closed)."""
    try:
        f = run(['git', '-C', data_root, 'fetch', '-q', 'origin', BRANCH], capture_output=True, text=True, timeout=20)
        if f.returncode != 0:
            return None
        r = run(['git', '-C', data_root, 'show', 'FETCH_HEAD:' + PATH], capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            return None
        return valid(json.loads(r.stdout))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def scale(cfg, unit_usd):
    """cfg with 1u = unit_usd: bankroll and every dollar cap scale with it (caps are linear in the unit), the unit counts stay the same."""
    if not unit_usd or not cfg.get('unit_usd'):
        return cfg
    k = unit_usd / cfg['unit_usd']
    cfg = dict(cfg, unit_usd=round(unit_usd, 2), bankroll_usd=round(cfg['bankroll_usd'] * k, 2))
    cfg['caps'] = {n: (round(v * k, 2) if v is not None else None) for n, v in cfg['caps'].items()}
    return cfg


def write_remote(s, gh_api):
    """Create or replace the file on nba-data. gh_api(args, stdin=None) runs `gh api ...` and returns stdout, raising on failure."""
    s = dict(valid(dict(s, t=int(time.time()))) or {})
    if not s:
        raise ValueError('invalid_settings')
    url = 'repos/{repo}/contents/' + PATH
    sha = None
    try:
        sha = (gh_api([url + '?ref=' + BRANCH, '-q', '.sha']) or '').strip() or None
    except Exception:
        sha = None                                     # first write: the file does not exist yet
    body = {'message': 'novig: live settings (live=%s, 1u=$%s) [skip ci]' % (s['live'], s['unit_usd']),
            'content': base64.b64encode((json.dumps(s) + '\n').encode()).decode(), 'branch': BRANCH}
    if sha:
        body['sha'] = sha
    gh_api(['-X', 'PUT', url, '--input', '-'], stdin=json.dumps(body))
    return s


def read_firestore(get=None):
    """The 1u saved from the page, {'unit_usd', 't'}, or None (missing, unreadable, out of range)."""
    try:
        if get is None:
            import requests
            get = lambda url: requests.get(url, timeout=8)
        r = get(FIRESTORE_DOC)
        if getattr(r, 'status_code', 0) != 200:
            return None
        f = r.json().get('fields') or {}
        num = lambda v: float(v.get('doubleValue', v.get('integerValue'))) if isinstance(v, dict) else None
        return {'unit_usd': parse_unit(num(f.get('unit_usd'))), 't': int(num(f.get('t')) or 0)}
    except Exception:
        return None


def unit_of(file_settings, cloud):
    """The unit saved last between the settings file and the page's Firestore doc (None if neither has one)."""
    best = None
    for s in (file_settings, cloud):
        if s and s.get('unit_usd') and (best is None or int(s.get('t') or 0) > int(best.get('t') or 0)):
            best = s
    return best['unit_usd'] if best else None

