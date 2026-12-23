"""Order placement: POST /v3/orders, signed NOVIG-V3 (scripts/novig_client.py). Imported only on --live.

Body per docs.novig.com (api-reference/execution/place-an-order): {outcomeId, price (decimal string on the grid), qty (contracts), tif, clientId}.
201 means QUEUED, not filled, and the answer is {orderId, clientId}. IOC: matches what it can now and the rest is cancelled, so nothing rests.

confirm() then reads what actually happened, with signed GETs only (account.Reader):
    GET /v3/orders/{id}                    status PENDING -> FILLED | CANCELED | REJECTED (an IOC that fills nothing is REJECTED)
    GET /v3/portfolio/fills?order={id}     one row per fill: qty (contracts), cost and fee (dollar strings); the price is 100 x cost / qty
Until both reads agree, the order stays `unconfirmed`. Not run against the exchange yet."""
import json
import os
import time
import uuid
from decimal import Decimal

PATH = '/v3/orders'


def body_for(outcome_id, price, qty, client_id=None, tif='IOC', ttl_ms=None):
    b = {'outcomeId': outcome_id, 'price': price, 'qty': int(qty), 'tif': tif, 'clientId': client_id or str(uuid.uuid4())}
    if ttl_ms is not None and tif in ('PO', 'GTT'):
        b['ttl'] = int(ttl_ms)
    return b


def signed_post(host, path, body, key, key_id, post=None, ts=None):
    """Sign and POST. `post` is requests.post by default; tests pass a fake, so no network. Returns (status, parsed answer or text)."""
    import scripts.novig_client as nc
    raw = json.dumps(body, separators=(',', ':')).encode()
    stamp, sig = nc.sign(key, 'POST', path, '', raw, ts=ts)
    headers = {'Novig-Key-Id': key_id, 'Novig-Timestamp': stamp, 'Novig-Signature': sig, 'Content-Type': 'application/json'}
    if post is None:
        import requests
        post = requests.post
    r = post(host.rstrip('/') + path, headers=headers, data=raw, timeout=15)
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, r.text[:300]


def signed_delete(host, path, key, key_id, delete=None, ts=None):
    """Sign and DELETE. `delete` is requests.delete by default; tests pass a fake, so no network. Returns (status, parsed answer or text)."""
    import scripts.novig_client as nc
    stamp, sig = nc.sign(key, 'DELETE', path, '', b'', ts=ts)
    headers = {'Novig-Key-Id': key_id, 'Novig-Timestamp': stamp, 'Novig-Signature': sig, 'Content-Type': 'application/json'}
    if delete is None:
        import requests
        delete = requests.delete
    r = delete(host.rstrip('/') + path, headers=headers, timeout=15)
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, r.text[:300]


def client(env=None):
    import scripts.novig_client as nc
    env = os.environ if env is None else env
    return nc._load_key(env['NOVIG_KEY_PATH']), env['NOVIG_KEY_ID']


def place(cl, host, outcome_id, price, qty, post=None, client_id=None, tif='IOC', ttl_ms=None):
    """cl = (private key, key id). Returns (body, status, answer)."""
    body = body_for(outcome_id, price, qty, client_id, tif=tif, ttl_ms=ttl_ms)
    status, ans = signed_post(host, PATH, body, cl[0], cl[1], post=post)
    return body, status, ans


def cancel(cl, host, order_id, delete=None):
    """Cancel a resting order via DELETE /v3/orders/{id}. Returns (status, answer)."""
    return signed_delete(host, '%s/%s' % (PATH, order_id), cl[0], cl[1], delete=delete)


TERMINAL = ('FILLED', 'CANCELED', 'REJECTED')


def _order(d):
    """GET /v3/orders/{id} answers the bare order for a trading key, or a map keyed by key id for a management key."""
    if isinstance(d, dict) and 'status' in d:
        return d
    if isinstance(d, dict):
        inner = [v for v in d.values() if isinstance(v, dict) and 'status' in v]
        if len(inner) == 1:
            return inner[0]
    return None


def total(items):
    """A confirm()-style answer from fill rows, for an order whose own status cannot be read (no order id came back)."""
    from .account import _dollars
    q = sum(int(f['qty']) for f in items)
    cost = sum((_dollars(f['cost']) for f in items), Decimal(0))
    fee = sum((_dollars(f.get('fee') or 0) for f in items), Decimal(0))
    if not q:
        return {'status': 'NO_FILLS', 'filled': 0, 'cost_usd': 0.0}
    return {'status': 'FROM_FILLS', 'filled': q, 'avg_px': round(float(100 * cost / q), 4), 'avg_fee': round(float(100 * fee / q), 6),
            'cost_usd': round(float(cost + fee), 2)}


def _fills(reader, order_id):
    from .account import Reader, _dollars
    items = Reader._page(reader.get('/v3/portfolio/fills', 'order=%s&limit=500' % order_id), 'items')
    items = [f for f in items if f.get('orderId') in (None, order_id)]
    q = sum(int(f['qty']) for f in items)
    cost = sum((_dollars(f['cost']) for f in items), Decimal(0))
    fee = sum((_dollars(f.get('fee') or 0) for f in items), Decimal(0))
    return q, cost, fee


def confirm(reader, order_id, qty, polls=8, gap=0.5, sleep=time.sleep):
    """What an order really did, or None when it cannot be told yet (keep it unconfirmed and look again next run).

    Returns {'status', 'filled', 'cost_usd'} plus 'avg_px' and 'avg_fee' (per contract, in price units, as the ledger stores them) when
    anything filled. The fills are read twice and must agree, since the fills list can trail the order status; a FILLED order must show
    its whole size. Read errors are not guessed around: they return None."""
    from .account import ReadError
    st = None
    for i in range(max(1, polls)):
        try:
            o = _order(reader.get('/v3/orders/%s' % order_id))
        except ReadError:
            o = None
        st = o.get('status') if o else None
        if st in TERMINAL:
            break
        if i < polls - 1:
            sleep(gap)
    if st not in TERMINAL:
        return None
    if st == 'REJECTED':
        return {'status': st, 'filled': 0, 'cost_usd': 0.0}
    try:
        first = _fills(reader, order_id)
        sleep(gap)
        second = _fills(reader, order_id)
    except (ReadError, KeyError, ValueError, TypeError, AttributeError):
        return None
    if first != second:
        return None
    q, cost, fee = second
    if q > int(qty) or (st == 'FILLED' and q != int(qty)):
        return None
    if not q:
        return {'status': st, 'filled': 0, 'cost_usd': 0.0}
    return {'status': st, 'filled': q, 'avg_px': round(float(100 * cost / q), 4), 'avg_fee': round(float(100 * fee / q), 6),
            'cost_usd': round(float(cost + fee), 2)}


def apply_confirm(row, res):
    """Write a confirm() answer into a ledger row. None leaves the row unconfirmed (counted as a full fill at its limit)."""
    if res is None:
        return row
    row.pop('unconfirmed', None)
    row.pop('resting', None)
    row.update(confirmed=True, order_status=res['status'], filled=res['filled'], cost_usd=res['cost_usd'])
    if res['filled']:
        row.update(avg_px=res['avg_px'], avg_fee=res['avg_fee'])
    return row
