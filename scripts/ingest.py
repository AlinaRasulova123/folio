"""Bulk loader for the price store (Twelve Data).

Downloads daily history for every ticker in a list and saves it to price_store/
(one Parquet file per ticker). After this runs, the API serves everything from
disk — no live call during a user request.

Run from the project root (folder that contains the `app` package):

    python scripts/ingest.py                         # load data/tickers.txt
    python scripts/ingest.py --file data/tickers_full.txt   # full ~270 universe
    python scripts/ingest.py --force                 # re-download everything
    python scripts/ingest.py AAPL MSFT               # just these tickers

Free Twelve Data tier allows 8 requests/minute, so this script waits ~8s
between tickers. The lean list (~55) takes ~8 minutes; the full list ~35.
Safe to stop (Ctrl+C) and re-run any time — finished tickers are skipped, so
it resumes where it left off.
"""
from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import data                     # noqa: E402
from app.config import LOOKBACK_YEARS     # noqa: E402

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RATE_SLEEP = 8.0   # seconds between calls (free tier = 8 requests/minute)


def load_ticker_list(path: str) -> list[str]:
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                out.append(line.upper())
    seen, uniq = set(), []
    for t in out:
        if t not in seen:
            seen.add(t); uniq.append(t)
    return uniq


def main() -> None:
    args = sys.argv[1:]
    force = "--force" in args
    # --file <path>
    path = os.path.join(_ROOT, "data", "tickers.txt")
    if "--file" in args:
        i = args.index("--file")
        path = args[i + 1]
        del args[i:i + 2]
    explicit = [a.upper() for a in args if not a.startswith("--")]

    tickers = explicit if explicit else load_ticker_list(path)
    total = len(tickers)

    if not data._api_key():
        print("!! No Twelve Data API key found.")
        print("   Create a file  td_key.txt  in this folder with your key inside,")
        print("   or run:  export TWELVEDATA_API_KEY=your_key_here")
        return

    print(f"Loading {total} tickers into '{data.STORE_DIR}/'  (force={force})")
    print(f"Pace: ~{RATE_SLEEP:.0f}s/ticker to respect the free 8/min limit.")
    print("-" * 60)

    ok, failed, skipped = 0, [], 0
    t0 = time.time()
    for i, t in enumerate(tickers, 1):
        if not force:
            existing = data._load(t)
            if existing is not None and not data._is_stale(existing):
                skipped += 1
                print(f"[{i:>3}/{total}] {t:<7} skip (already loaded)")
                continue
        s = data.get_price(t, LOOKBACK_YEARS, force=force)
        if s is not None and not s.empty:
            ok += 1
            print(f"[{i:>3}/{total}] {t:<7} OK   {len(s):>5} rows, to {s.index[-1].strftime('%Y-%m-%d')}")
        else:
            failed.append(t)
            print(f"[{i:>3}/{total}] {t:<7} FAILED")
        if i < total:
            time.sleep(RATE_SLEEP)

    print("-" * 60)
    print(f"Done in {time.time()-t0:.0f}s.  loaded={ok}  skipped={skipped}  failed={len(failed)}")
    if failed:
        print("Failed:", " ".join(failed))
        print("Re-run the same command to retry just the failed ones.")


if __name__ == "__main__":
    main()
