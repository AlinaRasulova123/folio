"""FastAPI application wiring the data layer, risk engine and portfolio logic.

Run locally:
    uvicorn app.main:app --reload
Then open http://127.0.0.1:8000/docs for an interactive API console.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from . import econometrics as eco
from . import allocate, data, income, optimize, portfolio, presets, review
from .config import USD_RUB_RATE
from .config import USD_RUB_RATE
from .models import (Action, CustomRequest, GuidedRequest, Holding, Metrics,
                     Note, PortfolioResponse, PresetRequest, ReviewRequest,
                     ReviewResponse, TopUpRequest)
from .universe import get_security, search_securities, CLASS_PROXY

app = FastAPI(title="FOLIO Portfolio API", version="0.1.0")

# Allow the frontend (any origin in dev) to call the API.
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)

# Friendly labels for the class-proxy ETFs used in guided mode.
_PROXY_LABEL = {
    "SPY": ("US stocks (broad)", "us_equity"),
    "EFA": ("International stocks", "international"),
    "AGG": ("Bonds", "bond"),
    "GLD": ("Gold", "gold"),
    "VNQ": ("Real estate (REIT)", "reit"),
    "BIL": ("Cash / money market", "cash"),
    "XLK": ("Technology", "us_equity"),
    "XLV": ("Healthcare", "us_equity"),
    "XLF": ("Financials", "us_equity"),
    "XLE": ("Energy", "us_equity"),
}


def _label_for(ticker: str) -> tuple[str, str]:
    if ticker in _PROXY_LABEL:
        return _PROXY_LABEL[ticker]
    sec = get_security(ticker)
    if sec:
        return sec.name, sec.asset_class
    return ticker, "us_equity"


def _assemble(weights: dict[str, float], amount: float, currency: str,
              mode: str, picks: list[str] | None,
              method: str = "rule",
              exclude: list[str] | None = None) -> PortfolioResponse:
    """Fetch data for the weighted tickers, score risk, build the response.

    `method` chooses how the WEIGHTS are set: "rule" keeps the goal-based
    allocation; the others optimise over the same universe (Max Sharpe, Min Vol,
    Risk Parity, Black-Litterman). `exclude` drops securities the user removed
    via the × on the result; the rest are renormalised to 100%.
    """
    drop = {t.upper() for t in (exclude or [])}
    if drop:
        weights = {t: w for t, w in weights.items() if t.upper() not in drop}
        if not weights:
            raise HTTPException(400, "No securities left after removals.")
    tickers = list(weights.keys())
    price_df, missing = data.get_prices(tickers)
    if price_df.empty:
        raise HTTPException(503, "Could not fetch price data for any ticker.")

    rets = eco.daily_returns(price_df)
    if not eco.enough_history(rets):
        raise HTTPException(422, "Not enough overlapping price history to estimate risk.")

    mu = eco.estimate_mu(rets)
    cov = eco.estimate_cov(rets)

    # Drop weights whose data is missing, renormalise over what remains.
    weights = {t: w for t, w in weights.items() if t in cov.columns}
    tot = sum(weights.values()) or 1.0
    weights = {t: w / tot for t, w in weights.items()}

    # Optimise the weights over the same universe when a method is chosen.
    if method and method != "rule" and len(weights) >= 2:
        views = eco.momentum_signal(price_df) if method == "black_litterman" else None
        weights = optimize.optimize_weights(method, mu, cov, weights, views)

    m = eco.portfolio_metrics(weights, mu, cov)

    class_map = {t: _label_for(t)[1] for t in weights}
    port_yield = income.portfolio_yield(weights, class_map)

    # Current price per share in the requested currency, and a real buy list
    # (whole shares that fit the budget) + leftover cash.
    rate = USD_RUB_RATE if currency == "rub" else 1.0
    prices_cur = {}
    for t in weights:
        try:
            prices_cur[t] = float(price_df[t].dropna().iloc[-1]) * rate
        except Exception:
            prices_cur[t] = 0.0
    # Reserve the minimum IBKR commission per order so the buy list stays within
    # budget once fees are added.
    n_orders = sum(1 for t in weights if prices_cur.get(t, 0) > 0)
    reserve = n_orders * 0.35 * rate
    shares_map, _ = allocate.discrete_allocation(weights, prices_cur, max(amount - reserve, amount * 0.5))

    comm_map = {t: allocate.ibkr_commission(int(shares_map.get(t, 0)), prices_cur.get(t, 0.0), rate)
                for t in weights}
    total_comm = round(sum(comm_map.values()), 2)
    spent = sum(int(shares_map.get(t, 0)) * prices_cur.get(t, 0.0) for t in weights)
    leftover = round(max(amount - spent - total_comm, 0.0), 2)

    holdings = []
    for t, w in sorted(weights.items(), key=lambda kv: -kv[1]):
        label, cls = _label_for(t)
        holdings.append(Holding(ticker=t, label=label, asset_class=cls,
                                weight=round(w, 4), amount=round(amount * w, 2),
                                yield_pct=round(income.estimate_yield(t, cls), 4),
                                price=round(prices_cur.get(t, 0.0), 2),
                                shares=int(shares_map.get(t, 0)),
                                commission=comm_map.get(t, 0.0)))

    notes = [Note(**n) for n in portfolio.diversification_notes(mode, weights, picks)]

    return PortfolioResponse(
        holdings=holdings,
        leftover_cash=round(leftover, 2),
        total_commission=total_comm,
        metrics=Metrics(
            expected_return=round(m["expected_return"], 4),
            volatility=round(m["volatility"], 4),
            sharpe=round(m["sharpe"], 3),
            var_95=round(m["var_95"], 4),
            stress_99=round(m["stress_99"], 4),
            diversification_benefit=round(m["diversification_benefit"], 4),
            income_yield=round(port_yield, 4),
        ),
        notes=notes,
        missing=missing,
        as_of=date.today().isoformat(),
    )


_WEB = Path(__file__).resolve().parent.parent / "web" / "index.html"


@app.get("/", response_class=HTMLResponse)
def index():
    """Serve the connected frontend from the same origin as the API."""
    try:
        return _WEB.read_text(encoding="utf-8")
    except FileNotFoundError:
        return HTMLResponse(
            "<h1>FOLIO API</h1><p>Frontend not found at web/index.html. "
            "The API works — see <a href='/docs'>/docs</a>.</p>"
        )


@app.get("/health")
def health():
    return {"status": "ok", "version": app.version}


@app.get("/securities/search")
def securities_search(q: str = "", limit: int = 20):
    """Search the investable universe (Twelve Data + local catalogue)."""
    return [
        {"ticker": s.ticker, "name": s.name, "asset_class": s.asset_class,
         "sector": s.sector,
         "yield_pct": round(income.estimate_yield(s.ticker, s.asset_class), 4)}
        for s in search_securities(q, limit)
    ]


@app.post("/portfolio/guided", response_model=PortfolioResponse)
def portfolio_guided(req: GuidedRequest):
    weights = portfolio.build_guided(req.goal, req.risk, req.horizon, req.sectors)
    return _assemble(weights, req.amount, req.currency, mode="guided",
                     picks=None, method=req.method, exclude=req.exclude)


@app.post("/portfolio/custom", response_model=PortfolioResponse)
def portfolio_custom(req: CustomRequest):
    if not req.tickers:
        raise HTTPException(400, "Provide at least one ticker.")
    weights = portfolio.build_custom(req.tickers, req.risk)
    return _assemble(weights, req.amount, req.currency, mode="custom",
                     picks=req.tickers, method=req.method, exclude=req.exclude)


@app.post("/portfolio/preset", response_model=PortfolioResponse)
def portfolio_preset(req: PresetRequest):
    """Build a ready-made model portfolio with its canonical fixed weights."""
    weights = presets.get_preset(req.name)
    if not weights:
        raise HTTPException(404, "Unknown preset.")
    return _assemble(dict(weights), req.amount, req.currency, mode="guided",
                     picks=None, method="rule")


@app.post("/portfolio/topup")
def portfolio_topup(req: TopUpRequest):
    """Allocate a new contribution across an existing portfolio's target
    weights, buying additional whole shares on top of current positions.
    Existing holdings are left untouched; only the new money is distributed."""
    weights = {t: float(w) for t, w in req.weights.items() if w and w > 0}
    if not weights:
        raise HTTPException(400, "Provide the portfolio weights to top up.")
    s = sum(weights.values()) or 1.0
    weights = {t: w / s for t, w in weights.items()}

    price_df, missing = data.get_prices(list(weights))
    if price_df.empty:
        raise HTTPException(503, "Could not fetch price data.")

    rate = USD_RUB_RATE if req.currency == "rub" else 1.0
    prices_cur = {}
    for t in weights:
        try:
            prices_cur[t] = float(price_df[t].dropna().iloc[-1]) * rate
        except Exception:
            prices_cur[t] = 0.0

    n_orders = sum(1 for t in weights if prices_cur.get(t, 0) > 0)
    reserve = n_orders * 0.35 * rate
    shares_map, _ = allocate.discrete_allocation(
        weights, prices_cur, max(req.amount - reserve, req.amount * 0.5))
    comm_map = {t: allocate.ibkr_commission(int(shares_map.get(t, 0)),
                                            prices_cur.get(t, 0.0), rate)
                for t in weights}
    total_comm = round(sum(comm_map.values()), 2)
    spent = sum(int(shares_map.get(t, 0)) * prices_cur.get(t, 0.0) for t in weights)
    leftover = round(max(req.amount - spent - total_comm, 0.0), 2)

    lines = []
    for t in weights:
        sh = int(shares_map.get(t, 0))
        if sh <= 0:
            continue
        label, _cls = _label_for(t)
        lines.append({"ticker": t, "label": label,
                      "price": round(prices_cur.get(t, 0.0), 2),
                      "shares": sh, "commission": comm_map.get(t, 0.0)})
    return {"lines": lines, "invested": round(spent, 2),
            "total_commission": total_comm, "leftover_cash": leftover,
            "currency": req.currency, "missing": missing,
            "as_of": date.today().isoformat()}


@app.post("/portfolio/review", response_model=ReviewResponse)
def portfolio_review(req: ReviewRequest):
    """Paid feature: review current holdings and advise what to trim, add,
    take profit on, or de-risk. Deterministic rules on fresh price data."""
    if not req.holdings:
        raise HTTPException(400, "Provide at least one holding.")
    holdings = [h.model_dump() for h in req.holdings]

    cur_w, total = review.current_weights(holdings)

    # Score the CURRENT portfolio's risk on real data.
    price_df, missing = data.get_prices(list(cur_w))
    if price_df.empty:
        raise HTTPException(503, "Could not fetch price data for the holdings.")
    rets = eco.daily_returns(price_df)
    if not eco.enough_history(rets):
        raise HTTPException(422, "Not enough overlapping price history to estimate risk.")
    mu = eco.estimate_mu(rets)
    cov = eco.estimate_cov(rets)
    w_for_risk = {t: w for t, w in cur_w.items() if t in cov.columns}
    tot = sum(w_for_risk.values()) or 1.0
    w_for_risk = {t: w / tot for t, w in w_for_risk.items()}
    m = eco.portfolio_metrics(w_for_risk, mu, cov)

    actions = [Action(**a) for a in
               review.compute_actions(holdings, total, req.drift_threshold, req.max_weight)]

    notes = []
    rb = review.risk_band_note(m["volatility"], req.risk_band_vol)
    if rb:
        notes.append(Note(**rb))

    return ReviewResponse(
        actions=actions,
        metrics=Metrics(
            expected_return=round(m["expected_return"], 4),
            volatility=round(m["volatility"], 4),
            sharpe=round(m["sharpe"], 3),
            var_95=round(m["var_95"], 4),
            stress_99=round(m["stress_99"], 4),
            diversification_benefit=round(m["diversification_benefit"], 4),
        ),
        total_value=round(total, 2),
        notes=notes,
        missing=missing,
        as_of=date.today().isoformat(),
    )
