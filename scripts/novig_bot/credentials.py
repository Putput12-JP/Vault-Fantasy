"""The Novig key saved on this computer by the Connect Novig modal (POST /connect on the local status server).

Two files, both git-ignored (novig-bot/state/) and both mode 0600 in a 0700 folder:
    novig_key.pem          the private key, exactly as pasted (PKCS8 or SEC1, no passphrase)
    novig_connection.json  {"key_id": ..., "host": ...}   the key id is not secret, but it is never served or logged either

Precedence: a saved connection wins over NOVIG_KEY_ID / NOVIG_KEY_PATH / NOVIG_HOST in the environment, because it is the newer, explicit choice (the
user just pasted it). Disconnect deletes both files and the environment values, if any, apply again. A saved connection is for READ-ONLY account reads
and the local status page only: `effective_env` is used by the status server, never by `python3 -m scripts.novig_bot run --live`, which still needs the
key pair in the real environment, live_allowed true in the config, and NOVIG_ALLOW_PRODUCTION=1 for the production host.

Nothing here logs, prints or returns the key or the key id. Errors are short codes."""
import json
import os
import re
import tempfile

from . import config as C

KEY_FILE = 'novig_key.pem'
META_FILE = 'novig_connection.json'
HOSTS = {C.PAPER, C.PRODUCTION}
MAX_PEM = 4096
KEY_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]{7,63}$')       # a Novig key id is a UUID; any short token of that shape passes, anything else is a typo


class Invalid(ValueError):
    """A request field failed validation. .code is a short, safe reason; the text never carries the value."""
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def parse_host(host):
    h = (C.PAPER if host in (None, '') else host)
    if not isinstance(h, str) or h.rstrip('/').lower() not in HOSTS:
        raise Invalid('invalid_host')
    return h.rstrip('/').lower()


def parse_key_id(key_id):
    if not isinstance(key_id, str) or not KEY_ID.match(key_id.strip()):
        raise Invalid('invalid_key_id')
    return key_id.strip()


def parse_pem(pem):
    """Return (key object, normalised PEM text). Ed25519 or P-256 only, no passphrase."""
    if not isinstance(pem, str) or not pem.strip() or len(pem) > MAX_PEM:
        raise Invalid('invalid_pem')
    text = pem.replace('\r\n', '\n').replace('\r', '\n').strip() + '\n'
    if not re.match(r'^-----BEGIN [A-Z ]*PRIVATE KEY-----\n', text) or 'ENCRYPTED' in text.split('\n', 1)[0]:
        raise Invalid('invalid_pem')
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec, ed25519
    except ImportError:
        # A missing package is not a bad key: say so, or the user re-pastes a good key forever.
        raise Invalid('crypto_missing')
    try:
        key = serialization.load_pem_private_key(text.encode(), password=None)
    except Exception:
        raise Invalid('invalid_pem')
    ok = isinstance(key, ed25519.Ed25519PrivateKey) or (isinstance(key, ec.EllipticCurvePrivateKey) and key.curve.name == 'secp256r1')
    if not ok:
        raise Invalid('unsupported_key_type')
    return key, text


def _write_private(path, data):
    """Atomic write, born 0600 (never world-readable even for an instant)."""
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=d, prefix='.tmp-')
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    os.chmod(path, 0o600)


class Store:
    def __init__(self, directory):
        self.dir = os.path.abspath(directory)
        self.key_path = os.path.join(self.dir, KEY_FILE)
        self.meta_path = os.path.join(self.dir, META_FILE)

    def save(self, key_id, pem_text, host):
        os.makedirs(self.dir, mode=0o700, exist_ok=True)
        try:
            os.chmod(self.dir, 0o700)
        except OSError:
            pass
        _write_private(self.key_path, pem_text.encode())
        try:
            _write_private(self.meta_path, json.dumps({'key_id': key_id, 'host': host}).encode())
        except BaseException:
            self.clear()
            raise

    def load(self):
        """{'key_id', 'host'} of a complete saved connection, else None (a half-written pair counts as none)."""
        try:
            with open(self.meta_path) as f:
                m = json.load(f)
            key_id, host = parse_key_id(m.get('key_id')), parse_host(m.get('host'))
        except (OSError, ValueError, AttributeError):
            return None
        return {'key_id': key_id, 'host': host} if os.path.isfile(self.key_path) else None

    def clear(self):
        gone = False
        for p in (self.key_path, self.meta_path):
            try:
                os.unlink(p)
                gone = True
            except FileNotFoundError:
                pass
        return gone


def effective_env(base, store):
    """The environment the status server reads the account with: the saved connection over the real environment (see the module note).
    A production host is allowed for reads here only; this dict never reaches the order path."""
    saved = store.load() if store else None
    if not saved:
        return base, None
    out = dict(base)
    out.update(NOVIG_KEY_ID=saved['key_id'], NOVIG_KEY_PATH=store.key_path, NOVIG_HOST=saved['host'])
    if C.is_production(saved['host']):
        out['NOVIG_ALLOW_PRODUCTION'] = '1'
    return out, 'saved'
