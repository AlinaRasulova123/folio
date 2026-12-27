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

    # Round each holding to the NEAREST whole number of shares of its target
    # value — not "spend every last cent". This keeps the real portfolio faithful
    # to the intended weights (each holding lands within half a share of target)
    # instead of over-buying expensive shares just to zero out the cash. Whatever
    # doesn't fit into whole shares stays as leftover cash, which we show plainly.
    shares = {}
    for t in tickers:
        p = prices[t]
        n = int(math.floor(target[t] / p))
        if target[t] - n * p >= p / 2.0:   # closer to round up than down
            n += 1
        shares[t] = n

    # If rounding up pushed the total over budget, drop one share at a time from
    # whichever holding is currently the most OVER its target value.
    spent = sum(shares[t] * prices[t] for t in tickers)
    guard = 0
    while spent > budget + 1e-9 and guard < 1000000:
        guard += 1
        cand = max((t for t in tickers if shares[t] > 0),
                   key=lambda t: shares[t] * prices[t] - target[t], default=None)
        if cand is None:
            break
        shares[cand] -= 1
        spent -= prices[cand]

    out = {t: shares.get(t, 0) for t in weights}
    leftover = budget - sum(out[t] * prices.get(t, 0) for t in weights)
    return out, round(max(leftover, 0.0), 2)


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
