"""Nightly price refresh for the FOLIO price store.

Re-downloads the latest daily closes for EVERY ticker already in price_store/
(one Parquet file per ticker) so the app serves fresh end-of-day prices each
morning without any live call during a user request.

Run from the project root (the folder that contains the `app` package):

    python scripts/refresh_prices.py            # refresh the whole store
    python scripts/refresh_prices.py AAPL MSFT  # just these tickers

Free Twelve Data tier allows 8 requests/minute, so this waits ~8s between
tickers; the downloader also backs off automatically if it hits the limit.
A ~130-ticker store takes ~17 minutes. Safe to stop (Ctrl+C) and re-run.

Progress is printed to the screen and appended to  logs/price_refresh.log
so you can check how the overnight run went.
"""
from __future__ import annotations

import glob
import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import data                     # noqa: E402
from app.config import LOOKBACK_YEARS     # noqa: E402

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RATE_SLEEP = 8.0   # seconds between calls (free tier = 8 requests/minute)
LOG_DIR = os.path.join(_ROOT, "logs")
LOG_PATH = os.path.join(LOG_DIR, "price_refresh.log")


def _log(line: str) -> None:
    """Print to screen and append to the log file with a timestamp."""
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    msg = f"{stamp}  {line}"
    print(msg, flush=True)
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(msg + "\n")
    except Exception:
        pass


def store_tickers() -> list[str]:
    """Every ticker that currently has a Parquet file in the store."""
    files = glob.glob(os.path.join(data.STORE_DIR, "*.parquet"))
    return sorted(os.path.splitext(os.path.basename(p))[0].upper() for p in files)


def main() -> None:
    explicit = [a.upper() for a in sys.argv[1:] if not a.startswith("--")]
    tickers = explicit if explicit else store_tickers()

    if not data._api_key():
        _log("ABORT: no Twelve Data API key (put it in td_key.txt or set TWELVEDATA_API_KEY).")
        return
    if not tickers:
        _log("Nothing to refresh: the price store is empty. Run scripts/ingest.py first.")
        return

    total = len(tickers)
    _log(f"=== Nightly refresh START — {total} tickers ===")
    ok, failed = 0, []
    t0 = time.time()

    for i, t in enumerate(tickers, 1):
        s = data.get_price(t, LOOKBACK_YEARS, force=True)   # force = always re-download
        if s is not None and not s.empty:
            ok += 1
            _log(f"[{i:>3}/{total}] {t:<7} OK   to {s.index[-1].strftime('%Y-%m-%d')} ({len(s)} rows)")
        else:
            failed.append(t)
            _log(f"[{i:>3}/{total}] {t:<7} FAILED")
        if i < total:
            time.sleep(RATE_SLEEP)

    _log(f"=== DONE in {time.time()-t0:.0f}s — refreshed={ok}  failed={len(failed)} ===")
    if failed:
        _log("Failed: " + " ".join(failed))


if __name__ == "__main__":
    main()
