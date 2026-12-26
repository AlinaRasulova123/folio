"""Portfolio construction and rule-based diversification advice.

Two entry points mirror the prototype's two modes:
  * build_guided  — goal / risk / horizon / sectors  -> weights
  * build_custom  — a user-chosen list of tickers     -> weights

Both always add defensive assets (bonds, gold, cash) around the growth sleeve,
then the risk engine scores the result. The advice is deterministic if-then
rules, not AI. Notes are returned as stable codes + data so the frontend can
render them in Russian or English.
"""
from __future__ import annotations

from .universe import CLASS_PROXY, SECTOR_PROXY, get_security

# Base growth fraction by goal, fine-tuned by horizon and the risk slider.
GOAL_BASE = {"preserve": 0.32, "balance": 0.60, "growth": 0.84}
HORIZON_ADJ = {"short": -0.12, "mid": 0.0, "long": 0.08}


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _risk_adj(risk: int) -> float:
    """Risk slider 0..100 -> growth-fraction nudge in [-0.12, +0.12]."""
    return (risk - 50) / 50.0 * 0.12


def build_income(risk: int, horizon: str) -> dict[str, float]:
    """Income goal: a portfolio tilted to dividend equity and higher-yield
    bonds, so the holder gets regular payouts rather than pure growth."""
    g = _clamp(0.55 + HORIZON_ADJ.get(horizon, 0.0) + _risk_adj(risk), 0.35, 0.72)
    defensive = 1.0 - g
    w: dict[str, float] = {}

    def add(t, x):
        w[t] = w.get(t, 0.0) + x

    # Income equity sleeve: dividend ETFs + REIT + international dividend.
    add("SCHD", g * 0.45)   # US dividend growers
    add("VYM",  g * 0.25)   # US high dividend
    add("VNQ",  g * 0.15)   # real-estate income
    add("EFA",  g * 0.15)   # international dividend
    # Income bond/cash sleeve: higher-yield mix than the default AGG,
    # plus a slice of gold as a crisis diversifier.
    add("LQD", defensive * 0.40)   # investment-grade corporate
    add("HYG", defensive * 0.18)   # high-yield
    add("TLT", defensive * 0.17)   # long treasuries
    add("GLD", defensive * 0.10)   # gold diversifier
    add("BIL", defensive * 0.15)   # cash buffer

    total = sum(w.values())
    return {t: x / total for t, x in w.items()}


def build_guided(goal: str, risk: int, horizon: str, sectors: list[str]) -> dict[str, float]:
    """Return {ticker: weight} for a guided portfolio, using class/sector ETFs."""
    if goal == "income":
        return build_income(risk, horizon)
    g = GOAL_BASE.get(goal, 0.60) + HORIZON_ADJ.get(horizon, 0.0) + _risk_adj(risk)
    g = _clamp(g, 0.15, 0.92)
    defensive = 1.0 - g

    w: dict[str, float] = {}

    def add(ticker, weight):
        w[ticker] = w.get(ticker, 0.0) + weight

    add(CLASS_PROXY["bond"], defensive * 0.60)
    add(CLASS_PROXY["gold"], defensive * 0.25)
    add(CLASS_PROXY["cash"], defensive * 0.15)

    if not sectors:
        add(CLASS_PROXY["us_equity"], g * 0.60)
        add(CLASS_PROXY["international"], g * 0.25)
        add(CLASS_PROXY["reit"], g * 0.15)
    else:
        add(CLASS_PROXY["us_equity"], g * 0.40)
        add(CLASS_PROXY["international"], g * 0.15)
        per = g * 0.45 / len(sectors)
        for s in sectors:
            proxy = SECTOR_PROXY.get(s, CLASS_PROXY["us_equity"])
            add(proxy, per)

    total = sum(w.values())
    return {t: x / total for t, x in w.items()}


def build_custom(tickers: list[str], risk: int) -> dict[str, float]:
    """Return {ticker: weight} for user-picked securities plus a defensive buffer."""
    g = _clamp(0.50 + _risk_adj(risk) * (0.38 / 0.12), 0.15, 0.90)
    defensive = 1.0 - g

    w: dict[str, float] = {}

    def add(ticker, weight):
        w[ticker] = w.get(ticker, 0.0) + weight

    tickers = [t.upper() for t in tickers]
    if tickers:
        per = g / len(tickers)
        for t in tickers:
            add(t, per)
    add(CLASS_PROXY["bond"], defensive * 0.60)
    add(CLASS_PROXY["gold"], defensive * 0.25)
    add(CLASS_PROXY["cash"], defensive * 0.15)

    total = sum(w.values())
    return {t: x / total for t, x in w.items()}


def diversification_notes(mode: str, weights: dict[str, float], picks: list[str] | None) -> list[dict]:
    """Deterministic, rule-based advice as {type, code, data, text}."""
    notes: list[dict] = []

    def _class_of(t: str) -> str | None:
        if t == CLASS_PROXY["gold"]:
            return "gold"
        if t == CLASS_PROXY["bond"]:
            return "bond"
        sec = get_security(t)
        return sec.asset_class if sec else None

    gold = sum(wt for t, wt in weights.items() if _class_of(t) == "gold")
    bond = sum(wt for t, wt in weights.items() if _class_of(t) == "bond")

    top = max(weights.items(), key=lambda kv: kv[1])
    if top[1] > 0.38:
        notes.append({
            "type": "warning", "code": "concentration",
            "data": {"name": top[0], "pct": round(top[1], 4)},
            "text": f"High concentration: {top[0]} is {top[1]*100:.0f}% of the portfolio.",
        })

    if mode == "custom" and picks:
        sectors = set()
        for t in picks:
            sec = get_security(t)
            sectors.add(sec.sector if sec else "Other")
        if len(picks) >= 2 and len(sectors) == 1:
            notes.append({
                "type": "warning", "code": "one_sector",
                "data": {"sector": next(iter(sectors))},
                "text": f"All your picks are one sector ({next(iter(sectors))}).",
            })
        notes.append({
            "type": "info", "code": "added_balance",
            "data": {"gold": round(gold, 4), "bond": round(bond, 4)},
            "text": f"Added gold {gold*100:.0f}% and bonds {bond*100:.0f}% for balance.",
        })
        has_gold = any(t.upper() == "GLD" for t in picks)
        has_bond = any((get_security(t) and get_security(t).asset_class == "bond") for t in picks)
        if not has_gold:
            notes.append({"type": "tip", "code": "tip_gold", "data": {}, "text": "Tip: add gold (GLD)."})
        elif not has_bond:
            notes.append({"type": "tip", "code": "tip_bond", "data": {}, "text": "Tip: add bonds (AGG or TLT)."})
    else:
        notes.append({
            "type": "info", "code": "added_balance",
            "data": {"gold": round(gold, 4), "bond": round(bond, 4)},
            "text": f"Holds gold {gold*100:.0f}% and bonds {bond*100:.0f}% as diversifiers.",
        })

    return notes
