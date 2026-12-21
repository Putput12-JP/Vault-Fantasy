"""Turn live trading on or off for the NBA recorder (scripts/novig_bot/at_lock.py) from this computer, through the GitHub CLI (`gh`) already signed in here.

The Connect Novig modal calls this through the local status server (POST /connect with "live": true, POST /live_off). Nothing here runs from a browser
directly and nothing is stored in Vault:

    arm(key_id, pem)   gh secret set NOVIG_KEY_ID / NOVIG_KEY_PEM   (values on stdin, never on a command line or in a log)
                       gh variable set NOVIG_ALLOW_PRODUCTION=1, NOVIG_BOT_KILL=0, then NOVIG_LIVE=1 last, so a half-done arm never trades
    disarm()           gh variable set NOVIG_LIVE=0 first (trading stops at the next lock poll), then deletes both secrets

GitHub stores secrets encrypted and passes them only to the recorder's Record step. Results are short codes; no key, key id or gh output is returned."""
import os
import shutil
import subprocess

REPO = os.environ.get('NOVIG_GH_REPO', 'Putput12-JP/Vault-Fantasy')
TIMEOUT = 30


class ArmError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _gh(args, run, stdin=None):
    try:
        r = run(['gh'] + args + ['--repo', REPO], input=stdin, capture_output=True, text=True, timeout=TIMEOUT)
    except FileNotFoundError:
        raise ArmError('gh_missing')
    except subprocess.TimeoutExpired:
        raise ArmError('gh_timeout')
    if r.returncode != 0:
        err = (r.stderr or '').lower()
        if 'auth login' in err or 'not logged' in err or 'authentication' in err:
            raise ArmError('gh_not_signed_in')
        if '403' in err or 'resource not accessible' in err or 'permission' in err:
            raise ArmError('gh_no_permission')
        raise ArmError('gh_failed')
    return r


def available(which=shutil.which):
    return which('gh') is not None


def arm(key_id, pem, run=subprocess.run):
    """Save the key to the repo's secrets and turn the recorder's live switches on. Raises ArmError(code)."""
    if not key_id or not (pem or '').strip():
        raise ArmError('missing_key')
    _gh(['secret', 'set', 'NOVIG_KEY_ID'], run, stdin=key_id)
    _gh(['secret', 'set', 'NOVIG_KEY_PEM'], run, stdin=pem.strip() + '\n')
    _gh(['variable', 'set', 'NOVIG_ALLOW_PRODUCTION', '--body', '1'], run)
    _gh(['variable', 'set', 'NOVIG_BOT_KILL', '--body', '0'], run)
    _gh(['variable', 'set', 'NOVIG_LIVE', '--body', '1'], run)      # last: the recorder trades only once everything above is in place
    return True


def disarm(run=subprocess.run):
    """Turn live trading off first, then delete the key from the repo's secrets. Raises ArmError(code) if live could not be turned off."""
    _gh(['variable', 'set', 'NOVIG_LIVE', '--body', '0'], run)
    for name in ('NOVIG_KEY_PEM', 'NOVIG_KEY_ID'):
        try:
            _gh(['secret', 'delete', name], run)
        except ArmError:
            pass                                                     # already gone, or not allowed: NOVIG_LIVE=0 has stopped trading either way
    return True


def gh_api(args, stdin=None, run=subprocess.run):
    """`gh api` against this repo ({repo} is filled in). Returns stdout; raises ArmError with a short code on failure."""
    args = [a.replace('{repo}', REPO) for a in args]
    try:
        r = run(['gh', 'api'] + args, input=stdin, capture_output=True, text=True, timeout=TIMEOUT)
    except FileNotFoundError:
        raise ArmError('gh_missing')
    except subprocess.TimeoutExpired:
        raise ArmError('gh_timeout')
    if r.returncode != 0:
        err = (r.stderr or '').lower()
        if 'auth login' in err or 'not logged' in err:
            raise ArmError('gh_not_signed_in')
        if '403' in err or 'resource not accessible' in err:
            raise ArmError('gh_no_permission')
        raise ArmError('gh_failed')
    return r.stdout

