"""Income / yield layer.

Estimated ANNUAL income yield per instrument (dividend yield for equity,
SEC / 30-day yield for bond & cash ETFs) plus income-oriented portfolio
construction. Yields here are approximate, public, slow-moving figures kept in
a static table — fine for a first version. To make them live later, replace
`estimate_yield` with a call to a fundamentals feed (Twelve Data /statistics,
Finnhub, EOD, …); nothing else changes.
"""
from __future__ import annotations

# Approximate annual income yield (decimal, e.g. 0.035 = 3.5%).
YIELDS = {
    # cash & bonds
    "BIL": 0.047, "SHV": 0.047, "SHY": 0.043, "GOVT": 0.040, "IEF": 0.038,
    "TLT": 0.042, "AGG": 0.039, "BND": 0.039, "LQD": 0.047, "VCIT": 0.049,
    "VCSH": 0.046, "HYG": 0.072, "JNK": 0.073, "TIP": 0.035, "MUB": 0.035,
    "EMB": 0.064,
    # dividend-focused equity ETFs
    "SCHD": 0.035, "VYM": 0.029, "DVY": 0.036, "HDV": 0.038, "SPYD": 0.045,
    "NOBL": 0.020,
    # broad equity ETFs
    "SPY": 0.013, "VOO": 0.013, "IVV": 0.013, "VTI": 0.013, "QQQ": 0.006,
    "DIA": 0.017, "IWM": 0.013, "VTV": 0.022, "VUG": 0.005, "RSP": 0.016,
    # international / reit / commodity
    "EFA": 0.030, "VEA": 0.031, "VWO": 0.030, "EEM": 0.026, "VGK": 0.032,
    "VNQ": 0.039, "SCHH": 0.038, "GLD": 0.0, "IAU": 0.0, "SLV": 0.0, "DBC": 0.0,
    # common dividend stocks (approx)
    "JNJ": 0.031, "PG": 0.024, "KO": 0.031, "PEP": 0.031, "XOM": 0.033,
    "CVX": 0.041, "VZ": 0.065, "T": 0.055, "JPM": 0.023, "HD": 0.024,
    "MCD": 0.023, "MMM": 0.055, "O": 0.055, "ABBV": 0.035, "PFE": 0.062,
    "MRK": 0.027, "IBM": 0.035, "WMT": 0.011,
    # low / no yield growth
    "AAPL": 0.005, "MSFT": 0.008, "NVDA": 0.0003, "AMZN": 0.0, "GOOGL": 0.005,
    "META": 0.004, "TSLA": 0.0, "AMD": 0.0, "AVGO": 0.012, "TSM": 0.013,
    "BABA": 0.0,
}

# Fallback yield by asset class when a ticker is not in the table.
CLASS_DEFAULT_YIELD = {
    "cash": 0.045, "bond": 0.040, "us_equity": 0.013,
    "international": 0.028, "reit": 0.038, "gold": 0.0,
}

# Bond categories a user can pick by target yield / risk (each maps to an ETF).
BOND_TYPES = [
    {"key": "short_treasury", "ticker": "SHY", "en": "Short Treasuries",   "ru": "Короткие гособлигации"},
    {"key": "long_treasury",  "ticker": "TLT", "en": "Long Treasuries",    "ru": "Длинные гособлигации"},
    {"key": "corporate",      "ticker": "LQD", "en": "Corporate (IG)",     "ru": "Корпоративные надёжные"},
    {"key": "high_yield",     "ticker": "HYG", "en": "High-yield",         "ru": "Высокодоходные"},
    {"key": "municipal",      "ticker": "MUB", "en": "Municipal",          "ru": "Муниципальные"},
]

# Dividend-equity ETFs offered as income quick-picks.
DIVIDEND_ETFS = ["SCHD", "VYM", "DVY", "HDV", "SPYD"]


def estimate_yield(ticker: str, asset_class: str = "us_equity") -> float:
    t = ticker.upper()
    if t in YIELDS:
        return YIELDS[t]
    return CLASS_DEFAULT_YIELD.get(asset_class, 0.0)


def portfolio_yield(weights: dict[str, float], class_map: dict[str, str]) -> float:
    """Weighted annual income yield of the portfolio."""
    tot = sum(weights.values()) or 1.0
    return sum(w * estimate_yield(t, class_map.get(t, "us_equity"))
               for t, w in weights.items()) / tot
