"""Order placement: POST /v3/orders, signed NOVIG-V3 (scripts/novig_client.py). Imported only on --live.

Body per docs.novig.com (api-reference/execution/place-an-order): {outcomeId, price (decimal string on the grid), qty (contracts), tif, clientId}.
201 means QUEUED, not filled, and the answer is {orderId, clientId}; fills arrive on the private stream, which this bot does not read, so a placed
order is recorded as `unconfirmed`. IOC: matches what it can now and the rest is cancelled, so nothing rests. Not run against the exchange yet."""
import json
import os
import uuid

PATH = '/v3/orders'


def body_for(outcome_id, price, qty, client_id=None):
    return {'outcomeId': outcome_id, 'price': price, 'qty': int(qty), 'tif': 'IOC', 'clientId': client_id or str(uuid.uuid4())}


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


def client(env=None):
    import scripts.novig_client as nc
    env = os.environ if env is None else env
    return nc._load_key(env['NOVIG_KEY_PATH']), env['NOVIG_KEY_ID']


def place(cl, host, outcome_id, price, qty, post=None):
    """cl = (private key, key id). Returns (body, status, answer)."""
    body = body_for(outcome_id, price, qty)
    status, ans = signed_post(host, PATH, body, cl[0], cl[1], post=post)
    return body, status, ans
