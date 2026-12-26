"""Discrete allocation: turn target weights + a budget into a real buy list.

Investors can't buy an arbitrary dollar slice of a share (unless the broker
offers fractional shares), so we convert each target amount into whole shares
at the current price, then greedily spend the leftover cash on the holdings
that are still furthest below their target — minimising both tracking error
and idle cash.
"""
from __future__ import annotations

import math


def discrete_allocation(weights: dict[str, float], prices: dict[str, float],
                        budget: float) -> tuple[dict[str, int], float]:
    """Return (shares_per_ticker, leftover_cash).

    weights: {ticker: weight 0..1}; prices and budget in the SAME currency.
    """
    tickers = [t for t in weights if prices.get(t, 0) > 0]
    if not tickers or budget <= 0:
        return {t: 0 for t in weights}, round(budget, 2)

    target = {t: budget * weights[t] for t in tickers}
    shares = {t: int(math.floor(target[t] / prices[t])) for t in tickers}
    spent = sum(shares[t] * prices[t] for t in tickers)
    remaining = budget - spent

    # Greedily spend the leftover cash: while we can still afford any share,
    # buy one more of the ticker that is currently furthest below its target
    # value (the gap may be negative — then we pick the "least over" one). This
    # keeps the weights close to target AND drives idle cash below one share.
    cheapest = min(prices[t] for t in tickers)
    guard = 0
    while remaining + 1e-9 >= cheapest and guard < 1000000:
        guard += 1
        best, best_gap = None, -1e18
        for t in tickers:
            if prices[t] > remaining + 1e-9:
                continue
            gap = target[t] - shares[t] * prices[t]   # how far below target ($)
            if gap > best_gap:
                best_gap, best = gap, t
        if best is None:
            break
        shares[best] += 1
        remaining -= prices[best]

    out = {t: shares.get(t, 0) for t in weights}
    return out, round(max(remaining, 0.0), 2)


def ibkr_commission(shares: int, price: float, rate: float = 1.0) -> float:
    """Interactive Brokers Pro (Tiered) commission for one US stock/ETF order,
    in the display currency. $0.0035/share, min $0.35/order, capped at 1% of
    the trade value. `rate` converts the USD fee into the display currency.
    """
    if shares <= 0 or price <= 0:
        return 0.0
    value = shares * price
    comm = max(0.35 * rate, 0.0035 * rate * shares)
    comm = min(comm, 0.01 * value)
    return round(comm, 2)
