"""Fees and depth. Prices are dollars on a $1 contract."""
from decimal import Decimal


def fee_per_contract(price, coef, rebate):
    """coef * p * (1 - p), less the taker rebate. The page promises 0.0695 with a 70% API rebate through
    Dec 31 2026, but market objects carry feeCoefficient 0.11. We use the market's number unless told
    otherwise, which is the harsher reading. Real commissions from fills are logged to check it."""
    p = float(price)
    return float(coef) * p * (1 - p) * (1 - float(rebate))


def coef_for(market, fee_cfg):
    if fee_cfg.get('coefficient') == 'market':
        c = market.get('feeCoefficient')
        return float(c) if c else float(fee_cfg['fallback_coefficient'])
    return float(fee_cfg['coefficient'])


def ask_levels(book, outcome):
    """[(price, qty)] we can buy at, cheapest first. Yes asks are the book's offers. No is the other side
    of the same book: a No buyer pays 1 minus a Yes bid."""
    md = book.get('marketData') or book
    if outcome == 'YES':
        lv = [(Decimal(o['px']['value']), Decimal(o['qty'])) for o in md.get('offers') or []]
        return sorted(lv)
    lv = [(Decimal(1) - Decimal(b['px']['value']), Decimal(b['qty'])) for b in md.get('bids') or []]
    return sorted(lv)


def plan_fill(levels, p_logged, unit_usd, max_usd, fee_fn, min_price, max_price):
    """Walk the book while price + fee stays at or under the price we logged the play at.
    Returns (contracts, limit_price, avg_price, avg_fee, reason)."""
    budget = min(float(unit_usd), float(max_usd))
    qty = 0.0
    spent = 0.0
    fees = 0.0
    limit = None
    for px, q in levels:
        px = float(px)
        if px < min_price or px > max_price:
            continue
        fee = fee_fn(px)
        if px + fee > p_logged:
            break
        take = min(float(q), (budget - spent) / (px + fee))
        take = int(take)       # whole contracts only
        if take < 1:
            continue
        qty += take
        spent += take * (px + fee)
        fees += take * fee
        limit = px
    if qty < 1:
        return 0, None, None, None, 'no ask at or under the logged price'
    return int(qty), limit, (spent - fees) / qty, fees / qty, None
