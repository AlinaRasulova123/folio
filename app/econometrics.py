"""Classical econometric risk engine.

Everything here is deterministic, transparent maths — no AI. Given a price
matrix and portfolio weights it estimates expected return and the covariance
matrix, then computes the portfolio's volatility, Value-at-Risk, Sharpe ratio
and diversification benefit. This is the production replacement for the
hard-coded numbers in the prototype.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.covariance import LedoitWolf

from .config import RISK_FREE, TRADING_DAYS, MIN_OBS


def daily_returns(price_df: pd.DataFrame) -> pd.DataFrame:
    """Robust simple daily returns.

    Handles the messy reality of an open universe: tickers with short history,
    bad ticks, or a constant price. Steps: compute pct-change, kill inf, clip
    obvious data glitches, keep only columns with enough individual history,
    align on the common dates, then drop any zero-variance (degenerate) column.
    This prevents the covariance estimator from blowing up on bad inputs.
    """
    rets = price_df.pct_change()
    rets = rets.replace([np.inf, -np.inf], np.nan)
    # Clip impossible daily moves (unadjusted splits / bad ticks) to keep the
    # covariance matrix sane without discarding the whole series.
    rets = rets.clip(lower=-0.9, upper=0.9)

    # Keep columns that individually have enough observations, so one brand-new
    # listing doesn't shrink the common window for everything else.
    good = [c for c in rets.columns if rets[c].notna().sum() >= MIN_OBS]
    if good:
        rets = rets[good]

    rets = rets.dropna(how="any")

    # Drop constant / near-constant columns (zero variance breaks the maths).
    if not rets.empty:
        keep = [c for c in rets.columns if float(rets[c].std()) > 1e-9]
        rets = rets[keep]
    return rets


def estimate_mu(returns: pd.DataFrame) -> pd.Series:
    """Annualised expected return per asset (historical mean).

    Historical mean is a noisy estimator — our research showed it should not be
    over-trusted — so callers display it as an estimate, and risk, not return,
    drives the allocation.
    """
    return returns.mean() * TRADING_DAYS


def estimate_cov(returns: pd.DataFrame) -> pd.DataFrame:
    """Annualised covariance matrix via Ledoit-Wolf shrinkage.

    Shrinkage keeps the matrix well-conditioned when assets are many or history
    is short — the standard fix for unstable sample covariance.
    """
    with np.errstate(divide="ignore", over="ignore", invalid="ignore"):
        lw = LedoitWolf().fit(returns.values)
        cov = lw.covariance_ * TRADING_DAYS
    return pd.DataFrame(cov, index=returns.columns, columns=returns.columns)


def portfolio_metrics(weights: dict[str, float], mu: pd.Series, cov: pd.DataFrame) -> dict:
    """Risk/return metrics for a weighted portfolio.

    weights: {ticker: weight}, should sum to ~1. Only tickers present in `cov`
    are used; weights are renormalised over those.
    """
    cols = [t for t in cov.columns if t in weights and weights[t] > 0]
    if not cols:
        raise ValueError("No overlap between weights and covariance matrix.")
    w = np.array([weights[t] for t in cols], dtype=float)
    w = w / w.sum()

    mu_v = mu.reindex(cols).fillna(0.0).values
    cov_m = cov.loc[cols, cols].values

    exp_ret = float(w @ mu_v)
    var_p = float(w @ cov_m @ w)
    vol = float(np.sqrt(max(0.0, var_p)))
    sharpe = (exp_ret - RISK_FREE) / vol if vol > 0 else float("nan")

    # Parametric annual Value-at-Risk (loss not exceeded with the given prob).
    var95 = max(0.0, 1.645 * vol - exp_ret)
    var99 = max(0.0, 2.326 * vol - exp_ret)   # a rarer, deeper stress year

    # Diversification benefit: how much lower the portfolio vol is than the
    # weighted-average standalone vol of its holdings.
    standalone = np.sqrt(np.diag(cov_m))
    wavg_vol = float(w @ standalone)
    div_benefit = (1.0 - vol / wavg_vol) if wavg_vol > 0 else 0.0

    return {
        "expected_return": exp_ret,
        "volatility": vol,
        "sharpe": sharpe,
        "var_95": var95,
        "stress_99": var99,
        "diversification_benefit": div_benefit,
        "used_tickers": cols,
    }


def enough_history(returns: pd.DataFrame) -> bool:
    return len(returns) >= MIN_OBS


def momentum_signal(price_df: pd.DataFrame, lookback: int = 252, skip: int = 21) -> dict:
    """12-minus-1-month momentum per asset (Jegadeesh-Titman): the return from
    ~12 months ago up to ~1 month ago. Used as a modest 'view' for Black-Litterman.
    Returns {ticker: momentum_return}; 0.0 when history is too short.
    """
    out = {}
    for c in price_df.columns:
        s = price_df[c].dropna()
        if len(s) < lookback + 5:
            out[c] = 0.0
            continue
        p_then = float(s.iloc[-lookback])
        p_skip = float(s.iloc[-skip])
        out[c] = (p_skip / p_then - 1.0) if p_then > 0 else 0.0
    return out
