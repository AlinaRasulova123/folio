"""Portfolio weight optimizers — the institutional methods.

All are long-only and fully invested (weights >= 0, sum to 1) with an optional
per-asset cap to avoid concentration. Everything is deterministic, transparent
optimisation on the estimated mean/covariance — no AI.

  max_sharpe       — Markowitz tangency portfolio (best return per unit risk)
  min_vol          — global minimum-variance portfolio
  risk_parity      — equal risk contribution (Bridgewater "All Weather" style)
  black_litterman  — market-implied equilibrium returns, optionally tilted by
                     views (e.g. momentum), then max-Sharpe on the posterior
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from .config import RISK_FREE


def _bounds_cons(n: int, cap: float):
    cap = max(cap, 1.0 / n)            # a cap below equal weight is infeasible
    bounds = [(0.0, cap)] * n
    cons = [{"type": "eq", "fun": lambda w: w.sum() - 1.0}]
    return bounds, cons


def _as_weights(cols, w) -> dict[str, float]:
    w = np.clip(np.asarray(w, dtype=float), 0, None)
    s = w.sum()
    w = w / s if s > 0 else np.ones(len(w)) / len(w)
    return {c: float(x) for c, x in zip(cols, w)}


def max_sharpe(mu: pd.Series, cov: pd.DataFrame, cap: float = 0.40) -> dict[str, float]:
    cols = list(cov.columns)
    n = len(cols)
    m = mu.reindex(cols).fillna(0.0).values
    S = cov.loc[cols, cols].values

    def neg_sharpe(w):
        ret = w @ m
        vol = np.sqrt(max(w @ S @ w, 1e-12))
        return -(ret - RISK_FREE) / vol

    bounds, cons = _bounds_cons(n, cap)
    res = minimize(neg_sharpe, np.ones(n) / n, method="SLSQP",
                   bounds=bounds, constraints=cons,
                   options={"maxiter": 600, "ftol": 1e-9})
    return _as_weights(cols, res.x if res.success else np.ones(n) / n)


def min_vol(cov: pd.DataFrame, cap: float = 0.40) -> dict[str, float]:
    cols = list(cov.columns)
    n = len(cols)
    S = cov.loc[cols, cols].values
    bounds, cons = _bounds_cons(n, cap)
    res = minimize(lambda w: w @ S @ w, np.ones(n) / n, method="SLSQP",
                   bounds=bounds, constraints=cons, options={"maxiter": 600})
    return _as_weights(cols, res.x if res.success else np.ones(n) / n)


def risk_parity(cov: pd.DataFrame, cap: float = 0.60) -> dict[str, float]:
    cols = list(cov.columns)
    n = len(cols)
    S = cov.loc[cols, cols].values

    def obj(w):
        vol = np.sqrt(max(w @ S @ w, 1e-12))
        mrc = S @ w / vol            # marginal risk contribution
        rc = w * mrc                 # risk contribution per asset
        target = vol / n             # we want them all equal
        return np.sum((rc - target) ** 2)

    bounds, cons = _bounds_cons(n, cap)
    res = minimize(obj, np.ones(n) / n, method="SLSQP",
                   bounds=bounds, constraints=cons,
                   options={"maxiter": 1000, "ftol": 1e-12})
    return _as_weights(cols, res.x if res.success else np.ones(n) / n)


def black_litterman(cov: pd.DataFrame, prior_w: dict[str, float],
                    views: dict[str, float] | None = None,
                    delta: float = 2.5, tau: float = 0.05,
                    view_conf: float = 0.4, cap: float = 0.40) -> dict[str, float]:
    """Market-implied equilibrium returns from the prior (rule) weights, blended
    with optional absolute views (e.g. momentum), then a max-Sharpe optimisation
    on the posterior expected returns."""
    cols = list(cov.columns)
    n = len(cols)
    S = cov.loc[cols, cols].values

    w_mkt = np.array([prior_w.get(c, 0.0) for c in cols], dtype=float)
    if w_mkt.sum() <= 0:
        w_mkt = np.ones(n) / n
    w_mkt = w_mkt / w_mkt.sum()

    pi = delta * S @ w_mkt           # reverse-optimised equilibrium returns

    if views:
        q = np.array([views.get(c, 0.0) for c in cols], dtype=float)
        P = np.eye(n)
        tauS = tau * S
        omega = np.diag(np.maximum(np.diag(P @ tauS @ P.T), 1e-8)) / max(view_conf, 1e-6)
        try:
            inv_tauS = np.linalg.inv(tauS + np.eye(n) * 1e-10)
            inv_omega = np.linalg.inv(omega)
            A = inv_tauS + P.T @ inv_omega @ P
            b = inv_tauS @ pi + P.T @ inv_omega @ q
            mu_bl = np.linalg.solve(A, b)
        except Exception:
            mu_bl = pi
    else:
        mu_bl = pi

    return max_sharpe(pd.Series(mu_bl, index=cols), cov, cap=cap)


def optimize_weights(method: str, mu: pd.Series, cov: pd.DataFrame,
                     prior_w: dict[str, float],
                     views: dict[str, float] | None = None) -> dict[str, float]:
    """Dispatch to the chosen method. 'rule' (or unknown) keeps prior weights."""
    if method == "max_sharpe":
        return max_sharpe(mu, cov)
    if method == "min_vol":
        return min_vol(cov)
    if method == "risk_parity":
        return risk_parity(cov)
    if method == "black_litterman":
        return black_litterman(cov, prior_w, views=views)
    return prior_w
