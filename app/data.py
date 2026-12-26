"""Data layer: download once, serve forever.

Primary source is **Twelve Data** (https://twelvedata.com) — a proper market-data
API that works reliably worldwide (free tier: 800 requests/day, 8 requests/min).
It replaces Stooq/Yahoo, which are blocked or unreliable from some regions.

API key resolution order:
  1. environment variable TWELVEDATA_API_KEY
  2. a plain-text file  td_key.txt  in the project root (one line: the key)

Architecture (unchanged): all history lives in a permanent on-disk store
(STORE_DIR), one Parquet file per ticker, filled in bulk by scripts/ingest.py
and read on every request. To swap providers later, change only the
_download_* functions below — everything downstream sees a price DataFrame.
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timedelta

import pandas as pd

from .config import CACHE_DIR, LOOKBACK_YEARS, STORE_DIR, STORE_STALE_DAYS

os.makedirs(STORE_DIR, exist_ok=True)
os.makedirs(CACHE_DIR, exist_ok=True)

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_TD_URL = "https://api.twelvedata.com/time_series"


# --------------------------------------------------------------------------- #
# API key
# --------------------------------------------------------------------------- #
def _api_key() -> str:
    k = os.environ.get("TWELVEDATA_API_KEY", "").strip()
    if k:
        return k
    for path in ("td_key.txt", os.path.join(_PROJECT_ROOT, "td_key.txt")):
        try:
            with open(path, encoding="utf-8") as f:
                k = f.read().strip()
            if k:
                return k
        except Exception:
            pass
    return ""


def _td_symbol(ticker: str) -> str:
    # Twelve Data uses a dot for share classes: BRK-B -> BRK.B
    return ticker.upper().replace("-", ".")


def symbol_search(query: str, limit: int = 30) -> list[dict]:
    """Search Twelve Data's symbol directory (thousands of tickers worldwide).

    Returns the raw rows (symbol, instrument_name, instrument_type, exchange,
    country, currency). Empty list if no key or on any error.
    """
    key = _api_key()
    if not key or not query.strip():
        return []
    try:
        import requests
        r = requests.get(
            "https://api.twelvedata.com/symbol_search",
            params={"symbol": query.strip(), "outputsize": limit, "apikey": key},
            timeout=12,
        )
        j = r.json()
        rows = j.get("data") if isinstance(j, dict) else None
        return rows or []
    except Exception:
        return []


# --------------------------------------------------------------------------- #
# Downloaders (swap these to change provider)
# --------------------------------------------------------------------------- #
def _download_twelvedata(ticker: str, outputsize: int = 2000) -> pd.Series | None:
    """Daily closes from Twelve Data. Returns a price Series or None."""
    try:
        import requests
    except Exception:
        print("  [twelvedata] the 'requests' package is missing")
        return None

    key = _api_key()
    if not key:
        print("  [twelvedata] NO API KEY — put it in td_key.txt or set TWELVEDATA_API_KEY")
        return None

    params = {
        "symbol": _td_symbol(ticker),
        "interval": "1day",
        "outputsize": outputsize,
        "apikey": key,
        "format": "JSON",
        "order": "ASC",
    }
    for attempt in range(4):
        try:
            r = requests.get(_TD_URL, params=params, timeout=25)
            j = r.json()
            # Error envelope
            if isinstance(j, dict) and j.get("status") == "error":
                msg = str(j.get("message", ""))
                code = j.get("code")
                if code == 429 or "limit" in msg.lower() or "credits" in msg.lower():
                    time.sleep(16)          # rate limited: wait out the minute
                    continue
                print(f"  [twelvedata] {ticker}: {msg[:90]}")
                return None
            values = j.get("values") if isinstance(j, dict) else None
            if not values:
                return None
            df = pd.DataFrame(values)
            if "datetime" not in df or "close" not in df:
                return None
            idx = pd.to_datetime(df["datetime"], errors="coerce")
            s = pd.Series(pd.to_numeric(df["close"], errors="coerce").values,
                          index=idx, name=ticker.upper()).dropna().sort_index()
            return s if not s.empty else None
        except Exception as e:
            print(f"  [twelvedata] {ticker}: {type(e).__name__}: {str(e)[:80]}")
            time.sleep(3)
    return None


def _download_stooq(ticker: str, start: str) -> pd.Series | None:
    """Legacy fallback (used only when no Twelve Data key is configured)."""
    try:
        import io
        import requests
        sym = ticker.lower() + ".us"
        url = f"https://stooq.com/q/d/l/?s={sym}&i=d"
        r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=12)
        raw = r.text or ""
        if r.status_code != 200 or not raw or raw.lstrip().startswith("<") or "No data" in raw:
            return None
        df = pd.read_csv(io.StringIO(raw))
        if df.empty or "Close" not in df or "Date" not in df:
            return None
        idx = pd.to_datetime(df["Date"], errors="coerce")
        s = pd.Series(pd.to_numeric(df["Close"], errors="coerce").values,
                      index=idx, name=ticker.upper()).dropna().sort_index()
        return s if not s.empty else None
    except Exception:
        return None


def _download(ticker: str, lookback_years: int) -> pd.Series | None:
    # Twelve Data is primary. Only fall back to Stooq when no key is set,
    # so we never waste time on hosts that time out.
    if _api_key():
        return _download_twelvedata(ticker)
    start = (datetime.utcnow() - timedelta(days=int(lookback_years * 365.25 + 10))).strftime("%Y-%m-%d")
    return _download_stooq(ticker, start)


# --------------------------------------------------------------------------- #
# Permanent store
# --------------------------------------------------------------------------- #
def _store_path(ticker: str) -> str:
    return os.path.join(STORE_DIR, f"{ticker.upper()}.parquet")


def _save(ticker: str, s: pd.Series) -> None:
    try:
        s.to_frame().to_parquet(_store_path(ticker))
    except Exception:
        pass


def _load(ticker: str) -> pd.Series | None:
    path = _store_path(ticker)
    if not os.path.exists(path):
        return None
    try:
        return pd.read_parquet(path).iloc[:, 0]
    except Exception:
        return None


def _is_stale(s: pd.Series) -> bool:
    try:
        last = pd.to_datetime(s.index[-1])
        return (datetime.utcnow() - last.to_pydatetime()).days > STORE_STALE_DAYS
    except Exception:
        return True


def _clean(s: pd.Series | None) -> pd.Series | None:
    """Sort by date and drop duplicate dates (some feeds send repeat rows),
    which otherwise break DataFrame alignment with 'duplicate labels'."""
    if s is None:
        return None
    s = s[~s.index.duplicated(keep="last")].sort_index()
    return s


def get_price(ticker: str, lookback_years: int = LOOKBACK_YEARS,
              force: bool = False) -> pd.Series | None:
    """Adjusted close for one ticker. Store first, live only when needed."""
    ticker = ticker.upper()
    stored = _clean(None if force else _load(ticker))
    if stored is not None and not _is_stale(stored):
        return stored
    fresh = _clean(_download(ticker, lookback_years))
    if fresh is not None and not fresh.empty:
        _save(ticker, fresh)
        return fresh
    return stored    # download failed: keep serving whatever we already have


def update_store(ticker: str, lookback_years: int = LOOKBACK_YEARS) -> bool:
    s = get_price(ticker, lookback_years, force=True)
    return s is not None and not s.empty


def get_prices(tickers: list[str], lookback_years: int = LOOKBACK_YEARS):
    """Aligned price matrix for several tickers → (price_df, missing)."""
    series, missing = {}, []
    for t in tickers:
        s = get_price(t, lookback_years)
        if s is None or s.empty:
            missing.append(t.upper())
        else:
            series[t.upper()] = s
    if not series:
        return pd.DataFrame(), missing
    price_df = pd.DataFrame(series).sort_index()
    return price_df, missing
