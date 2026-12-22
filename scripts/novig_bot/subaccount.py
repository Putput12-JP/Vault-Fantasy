"""The bot's own Novig subaccount and its trading key, made from this computer with the saved management key (docs.novig.com/api/subaccounts).

Novig's Profile screen makes only a `management` key, and a management key can never place an order (403 SCOPE_INSUFFICIENT, found on the
first live order, Dec 21 2026). Orders need a `trading` key, which belongs to one subaccount with its own wallet. Novig makes those only
through the API, so the Connect Novig modal calls POST /trading_key on the local status server (server.py), which runs, in order:

    fund_and_wait(direction='defund')   Withdraw from bot: the same transfer back to the main balance (POST /trading_withdraw)
    new_keypair()          an Ed25519 key pair made here; Novig receives only the public half ("We receive only the public half of each keypair")
    open_sub()             POST /v3/account/subaccounts {label, publicKey (SPKI PEM), algorithm}: opens the subaccount, its wallet and its trading key
    fund_and_wait()        POST /v3/account/subaccounts/{keyId}/transfer {direction: fund, amount (dollar string, 5 places), clientTransferId},
                           then GET .../transfers/{id} until Applied or Rejected (a 202 means accepted, not moved)

All three are signed by the management key. The private trading key is saved next to the management key (0600, git-ignored) and goes to the
recorder's GitHub secrets through arm.py, the same way the management key did. The amount is always the one the owner typed and confirmed."""
import json
import time
from decimal import Decimal, InvalidOperation

from .account import ReadError

LABEL = 'Vault bot'
MAX_FUND_USD = Decimal('1000')        # a typo guard on one transfer, not a bet size: the bot's own caps still decide what it spends
DONE = ('Applied', 'Rejected')


def new_keypair():
    """(private PEM, public SPKI PEM) for a fresh Ed25519 key."""
    from cryptography.hazmat.primitives import serialization as s
    from cryptography.hazmat.primitives.asymmetric import ed25519
    k = ed25519.Ed25519PrivateKey.generate()
    priv = k.private_bytes(s.Encoding.PEM, s.PrivateFormat.PKCS8, s.NoEncryption()).decode()
    pub = k.public_key().public_bytes(s.Encoding.PEM, s.PublicFormat.SubjectPublicKeyInfo).decode()
    return priv, pub


def parse_amount(v):
    """A transfer amount in dollars as Novig's 5-place string, or None for no transfer. Raises ValueError on anything else."""
    if v is None or v == '' or v == 0:
        return None
    if isinstance(v, bool):
        raise ValueError('amount')
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        raise ValueError('amount')
    if not d.is_finite() or d <= 0 or d > MAX_FUND_USD or d.as_tuple().exponent < -2:
        raise ValueError('amount')
    return '%.5f' % d


def _post(reader, path, body):
    return reader.call('POST', path, body=json.dumps(body, separators=(',', ':')).encode())


def list_subs(reader):
    d = reader.get('/v3/account/subaccounts')
    return [s for s in d if isinstance(s, dict) and s.get('keyId')] if isinstance(d, list) else []


def open_sub(reader, public_pem, label=LABEL):
    d = _post(reader, '/v3/account/subaccounts', {'label': label, 'publicKey': public_pem, 'algorithm': 'Ed25519'})
    if not isinstance(d, dict) or not d.get('keyId'):
        raise ValueError('no keyId in the answer')
    return d['keyId']


def fund_and_wait(reader, key_id, amount, client_id, sleep=time.sleep, tries=10, gap=1.0, direction='fund'):
    """Move `amount` (a parse_amount string) into the subaccount (direction 'fund') or back to the main balance ('defund'), and wait for the
    transfer to land. Returns {'status', 'amount', 'direction'}; status stays 'Requested' if Novig has not applied it after `tries` reads (it
    may still land: the next /state shows the balance)."""
    if direction not in ('fund', 'defund'):
        raise ValueError('direction')
    try:
        d = _post(reader, '/v3/account/subaccounts/%s/transfer' % key_id, {'direction': direction, 'amount': amount, 'clientTransferId': client_id})
    except ReadError as e:
        if e.http and e.http < 500 or e.http == 503:       # refused: nothing moved
            raise
        raise ReadError('transfer_unknown', e.http)         # no answer: it may have moved, so never invite a blind retry
    tid, status = (d or {}).get('transferId'), (d or {}).get('status') or 'Requested'
    for _ in range(tries if tid else 0):
        if status in DONE:
            break
        sleep(gap)
        try:
            status = (reader.get('/v3/account/subaccounts/%s/transfers/%s' % (key_id, tid)) or {}).get('status') or status
        except ReadError:                                  # Novig already accepted it: a failed status read is not a failed transfer
            pass
    return {'status': status, 'amount': amount, 'direction': direction}


def balance_of(reader, key_id):
    """The subaccount's cash balance in dollars (Decimal), read with the management key; None if it is not listed."""
    for s in list_subs(reader):
        if s['keyId'] == key_id:
            return Decimal(str(s.get('balance') or '0'))
    return None


def withdraw_amount(v, balance):
    """What to move back: 'all' is the whole cash balance (money in open bets is not cash, so it stays until they settle), else a parse_amount
    string no larger than the balance. Raises ValueError."""
    if balance is None or balance <= 0:
        raise ValueError('empty')
    if v == 'all':
        return '%.5f' % balance.quantize(Decimal('0.00001'))
    amt = parse_amount(v)
    if amt is None or Decimal(amt) > balance:
        raise ValueError('amount')
    return amt
