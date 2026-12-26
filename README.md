# FOLIO — Portfolio backend (Phase 2)

FastAPI service that turns a user's choices into a diversified portfolio and
scores its risk with a **classical econometric model** — no AI, no "market
prediction". It pulls **real price history for any ticker** (yfinance), estimates
the covariance (Ledoit-Wolf shrinkage) and expected returns, and returns weights
plus risk metrics (volatility, VaR, Sharpe) and rule-based diversification advice.

This is the backend for the clickable prototype — the same logic, but on a server
and with real data instead of hard-coded numbers.

## Run locally

```bash
cd folio-backend
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then open:

* **http://127.0.0.1:8000/** — the **connected app** (the prototype UI wired to
  this API; pick a profile or securities and see weights and risk on real data).
* **http://127.0.0.1:8000/docs** — an interactive console for the raw API.

The first request for a ticker downloads its history (a few seconds); after that
it is cached on disk and instant. The app is served from the same address as the
API, so the browser lets them talk to each other — a published web page could not
reach a server on your machine, which is why the frontend lives here.

## Endpoints

| Method | Path | What it does |
|---|---|---|
| GET  | `/health` | Service check |
| GET  | `/securities/search?q=NVDA` | Search the universe (starter catalogue here; a data provider in production) |
| POST | `/portfolio/guided` | Build from goal / risk / horizon / sectors |
| POST | `/portfolio/custom` | Build from a list of tickers the user picked |
| POST | `/portfolio/review` | **Paid feature:** review current holdings → take-profit / trim / add / de-risk signals (drift + risk rules on fresh data) |

Prices come from **Stooq** (free, reliable) with yfinance as a fallback, so the
app no longer depends on Yahoo being reachable.

### Example — guided portfolio

```bash
curl -X POST http://127.0.0.1:8000/portfolio/guided \
  -H "Content-Type: application/json" \
  -d '{"amount":10000,"currency":"usd","goal":"balance","risk":50,"horizon":"mid","sectors":["technology"]}'
```

### Example — custom (user picks securities)

```bash
curl -X POST http://127.0.0.1:8000/portfolio/custom \
  -H "Content-Type: application/json" \
  -d '{"amount":10000,"risk":50,"tickers":["NVDA","AMD","TSLA"]}'
```

The response contains `holdings` (ticker, weight, amount), `metrics`
(expected_return, volatility, sharpe, var_95, stress_99, diversification_benefit)
and `notes` (rule-based advice).

## How it maps to the layers we discussed

| File | Role |
|---|---|
| `app/data.py` | **Data layer** — fetches & caches price history for ANY ticker. Swap this one file to move from yfinance to a paid provider (Polygon, Tiingo, EOD, Finnhub) for full market coverage. |
| `app/econometrics.py` | **Risk engine** — returns, Ledoit-Wolf covariance, VaR, Sharpe, diversification. Deterministic maths. |
| `app/portfolio.py` | **Construction + advice** — guided & custom weights, rule-based diversification notes. |
| `app/universe.py` | **Universe** — starter catalogue + class/sector ETF proxies. |
| `app/models.py` | Request/response schemas. |
| `app/main.py` | API endpoints + serves the connected frontend at `/`. |
| `web/index.html` | **Connected frontend** — bilingual UI that calls the API. |

## Where risk comes from

Expected returns are historical estimates (noisy — our research showed they
should not be over-trusted, so **risk**, not return, drives the allocation).
Covariance uses **Ledoit-Wolf shrinkage** for stability. Portfolio volatility is
`σ = √(wᵀΣw)`; VaR 95% is the parametric annual loss not exceeded with 95%
probability. For production, the next upgrade is **GARCH** for time-varying
volatility — it slots into `econometrics.py` without touching the rest.

## Not investment advice

A prototype backend. Model estimates, not forecasts. Historical patterns may not
repeat.
