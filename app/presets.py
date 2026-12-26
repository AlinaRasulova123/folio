"""Ready-made model portfolios ("готовые наборы") — one-click allocations
with canonical, fixed weights. These are well-known, defensible templates;
the weights are intentional, so they are served as-is (method="rule"), not
re-optimised. Tickers are mainstream, liquid ETFs available on the data feed;
if one is unavailable it is dropped and the rest renormalise.
"""
from __future__ import annotations

# key -> {ticker: target weight}.  Weights sum to 1.0.
PRESETS: dict[str, dict[str, float]] = {
    # Ray Dalio's All-Weather: balanced across growth, rates and inflation.
    "all_weather": {
        "SPY": 0.30,   # US equity
        "TLT": 0.40,   # long-term Treasuries
        "AGG": 0.15,   # intermediate bonds
        "GLD": 0.075,  # gold
        "DBC": 0.075,  # broad commodities
    },
    # Bogleheads three-fund: total US + international + bonds.
    "three_fund": {
        "SPY": 0.50,   # US equity
        "EFA": 0.30,   # developed international equity
        "BND": 0.20,   # US aggregate bonds
    },
    # Dividend income: steady payers + REIT + bonds.
    "dividend": {
        "SCHD": 0.40,  # quality dividend growth
        "VYM": 0.30,   # high dividend yield
        "VNQ": 0.15,   # real estate (REIT)
        "BND": 0.15,   # bonds for stability
    },
}


def get_preset(name: str) -> dict[str, float] | None:
    return PRESETS.get(name)
