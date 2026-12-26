"""Global constants and model parameters.

These mirror the prototype so the backend produces consistent results, but here
the covariance and expected returns are ESTIMATED from real price history
instead of being hard-coded.
"""

# Risk-free rate (annual), used for the Sharpe ratio and VaR.
RISK_FREE = 0.04

# Trading days per year (for annualising daily statistics).
TRADING_DAYS = 252

# How much history to pull for estimating risk (years).
LOOKBACK_YEARS = 5

# Currency conversion (nominal — the production version uses a live FX feed).
USD_RUB_RATE = 90.0

# Permanent price store, filled once by scripts/ingest.py and read on every
# request (no expiry). This is the "download once, serve forever" layer.
STORE_DIR = "price_store"

# Short-lived cache for tickers NOT in the store (looked up live on demand).
CACHE_DIR = "price_cache"

# A stored series older than this many days is considered stale and refreshed
# on access (so prices stay reasonably current without a nightly job).
# 1 = refresh daily: the first use of a ticker each day pulls the latest close.
STORE_STALE_DAYS = 1

# Minimum number of overlapping observations required to trust an estimate.
MIN_OBS = 120
