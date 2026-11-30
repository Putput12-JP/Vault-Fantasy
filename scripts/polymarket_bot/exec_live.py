"""Order placement through the official SDK (pip install polymarket-us). Imported only on --live.

NOT TESTED against the live exchange. The SDK shapes below follow docs.polymarket.us. Every response is
stored raw in the ledger. When the response does not clearly report fills the row is marked 'unconfirmed'
and the bot will not order that play again until a person looks."""
import os


def client():
    from polymarket_us import PolymarketUS
    return PolymarketUS(key_id=os.environ['POLYMARKET_KEY_ID'], secret_key=os.environ['POLYMARKET_SECRET_KEY'])


def place(cl, slug, outcome, limit_px, qty):
    """IOC limit buy: fills at or below limit_px now, and the rest is cancelled, so nothing rests."""
    body = {
        'marketSlug': slug,
        'intent': 'ORDER_INTENT_BUY_LONG' if outcome == 'YES' else 'ORDER_INTENT_BUY_SHORT',
        'type': 'ORDER_TYPE_LIMIT',
        'price': {'value': '%.2f' % limit_px, 'currency': 'USD'},
        'quantity': int(qty),
        'tif': 'TIME_IN_FORCE_IMMEDIATE_OR_CANCEL',
        'manualOrderIndicator': 'MANUAL_ORDER_INDICATOR_AUTOMATIC',
        'synchronousExecution': True,
        'maxBlockTime': '5',
    }
    resp = cl.orders.create(body)
    return body, resp


def filled_from(resp):
    """(contracts, avg_price) when the response lists executions, else None (unconfirmed)."""
    ex = (resp or {}).get('executions') if isinstance(resp, dict) else None
    if ex is None:
        return None
    qty = 0.0
    notional = 0.0
    for e in ex:
        if str(e.get('type', '')).endswith(('PARTIAL_FILL', 'FILL')):
            q = float(e.get('lastShares') or e.get('quantity') or 0)
            px = e.get('lastPx') or e.get('price') or {}
            px = float(px.get('value') if isinstance(px, dict) else px or 0)
            qty += q
            notional += q * px
    return (qty, notional / qty) if qty else (0.0, 0.0)
