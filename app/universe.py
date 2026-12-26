from __future__ import annotations
"""The investable universe.

In the prototype the catalogue was a fixed list. Here it is still a curated
starter set, but every entry is a REAL ticker whose price history the data
layer can fetch. In production `search_securities` would query the market-data
provider so that any tradable security is reachable, not just this list.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Security:
    ticker: str
    name: str
    asset_class: str   # one of CLASSES below
    sector: str        # free-form sector label (for equities)


# Asset classes used for diversification logic.
CLASSES = ["us_equity", "international", "bond", "gold", "reit", "cash"]

# Representative ETFs for each asset class — used to build guided portfolios
# from real data (so the covariance is estimated, not assumed).
CLASS_PROXY = {
    "us_equity": "SPY",
    "international": "EFA",
    "bond": "AGG",
    "gold": "GLD",
    "reit": "VNQ",
    "cash": "BIL",
}

# Sector -> representative ETF, for the guided "what interests you" picker.
SECTOR_PROXY = {
    "technology": "XLK",
    "healthcare": "XLV",
    "financials": "XLF",
    "energy": "XLE",
    "international": "EFA",
    "reit": "VNQ",
}

# Starter catalogue for the "Pro" mode security search. Extend freely — the
# data layer will fetch whatever ticker is requested.
CATALOG = [
    Security("SPY", "S&P 500 ETF", "us_equity", "Broad US"),
    Security("QQQ", "Nasdaq 100 ETF", "us_equity", "Technology"),
    Security("NVDA", "NVIDIA", "us_equity", "Technology"),
    Security("MSFT", "Microsoft", "us_equity", "Technology"),
    Security("AAPL", "Apple", "us_equity", "Technology"),
    Security("AMD", "AMD", "us_equity", "Technology"),
    Security("TSLA", "Tesla", "us_equity", "Technology"),
    Security("AVGO", "Broadcom", "us_equity", "Technology"),
    Security("UNH", "UnitedHealth", "us_equity", "Healthcare"),
    Security("LLY", "Eli Lilly", "us_equity", "Healthcare"),
    Security("JNJ", "Johnson & Johnson", "us_equity", "Healthcare"),
    Security("JPM", "JPMorgan", "us_equity", "Financials"),
    Security("BAC", "Bank of America", "us_equity", "Financials"),
    Security("V", "Visa", "us_equity", "Financials"),
    Security("XOM", "Exxon Mobil", "us_equity", "Energy"),
    Security("CVX", "Chevron", "us_equity", "Energy"),
    Security("TSM", "Taiwan Semiconductor", "international", "Technology"),
    Security("BABA", "Alibaba", "international", "Consumer"),
    Security("EEM", "Emerging Markets ETF", "international", "Broad Intl"),
    Security("EFA", "Developed Markets ETF", "international", "Broad Intl"),
    Security("VNQ", "US REIT ETF", "reit", "Real estate"),
    Security("GLD", "Gold ETF", "gold", "Gold"),
    Security("TLT", "20Y Treasury ETF", "bond", "Bonds"),
    Security("AGG", "US Aggregate Bond ETF", "bond", "Bonds"),
    Security("BIL", "1-3M T-Bill ETF", "cash", "Cash"),
    # Income instruments (dividend equity + bond categories)
    Security("SCHD", "Dividend Equity ETF", "us_equity", "Dividend"),
    Security("VYM", "High Dividend ETF", "us_equity", "Dividend"),
    Security("DVY", "Select Dividend ETF", "us_equity", "Dividend"),
    Security("HDV", "High Dividend ETF", "us_equity", "Dividend"),
    Security("SPYD", "High Dividend ETF", "us_equity", "Dividend"),
    Security("LQD", "Investment-grade Corp Bonds", "bond", "Bonds"),
    Security("HYG", "High-yield Bonds", "bond", "Bonds"),
    Security("SHY", "1-3Y Treasury ETF", "bond", "Bonds"),
    Security("MUB", "Municipal Bonds ETF", "bond", "Bonds"),
]

_BY_TICKER = {s.ticker: s for s in CATALOG}


def get_security(ticker: str) -> Security | None:
    return _BY_TICKER.get(ticker.upper())


def _classify(instrument_type: str, name: str, country: str) -> tuple[str, str]:
    """Best-effort (asset_class, short tag) from a symbol-search row."""
    n = (name or "").lower()
    t = (instrument_type or "").lower()
    is_fund = ("etf" in t) or ("fund" in t) or ("trust" in t)
    if is_fund:
        if any(w in n for w in ("bond", "treasury", "aggregate", "fixed income",
                                "municipal", "corporate", "credit")):
            return "bond", "Bond ETF"
        if any(w in n for w in ("gold", "silver", "precious", "platinum")):
            return "gold", "Commodity"
        if any(w in n for w in ("reit", "real estate", "property")):
            return "reit", "REIT"
        if any(w in n for w in ("money market", "t-bill", "treasury bill",
                                "ultra short", "cash")):
            return "cash", "Cash"
        return "us_equity", "ETF"
    # individual security
    cls = "us_equity" if (country or "").strip() in ("United States", "", "USA") else "international"
    tag = "Stock" if cls == "us_equity" else (country or "Intl")
    return cls, tag


def _catalog_search(q: str, limit: int) -> list[Security]:
    if not q:
        return CATALOG[:limit]
    hits = [s for s in CATALOG
            if q in s.ticker or q in s.name.upper() or q in s.sector.upper()]
    return hits[:limit]


def search_securities(query: str, limit: int = 20) -> list[Security]:
    """Search the full universe via Twelve Data, with the local catalogue as
    fallback (used when there is no API key or the search returns nothing)."""
    # Import here to avoid a circular import at module load.
    from . import data

    q = query.strip().upper()
    rows = data.symbol_search(query, limit=limit * 3) if q else []
    if rows:
        out: list[Security] = []
        seen: set[str] = set()
        # Prefer US-listed / USD rows; they fetch reliably by bare symbol.
        rows.sort(key=lambda r: (
            0 if (r.get("country") == "United States") else 1,
            0 if (r.get("currency") == "USD") else 1,
        ))
        for r in rows:
            sym = (r.get("symbol") or "").upper()
            if not sym or " " in sym or sym in seen:
                continue
            seen.add(sym)
            cls, tag = _classify(r.get("instrument_type", ""),
                                 r.get("instrument_name", ""), r.get("country", ""))
            out.append(Security(sym, r.get("instrument_name") or sym, cls, tag))
            if len(out) >= limit:
                break
        if out:
            return out
    # Fallback: curated starter catalogue.
    return _catalog_search(q, limit)
