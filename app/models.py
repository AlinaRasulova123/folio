"""Pydantic request/response schemas for the API."""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class GuidedRequest(BaseModel):
    amount: float = Field(10000, ge=0)
    currency: str = Field("usd", pattern="^(usd|rub)$")
    goal: str = Field("balance", pattern="^(preserve|balance|growth|income)$")
    risk: int = Field(50, ge=0, le=100)
    horizon: str = Field("mid", pattern="^(short|mid|long)$")
    sectors: list[str] = Field(default_factory=list)
    method: str = Field("rule", pattern="^(rule|max_sharpe|min_vol|risk_parity|black_litterman)$")
    exclude: list[str] = Field(default_factory=list)  # tickers removed via the × on the result


class CustomRequest(BaseModel):
    amount: float = Field(10000, ge=0)
    currency: str = Field("usd", pattern="^(usd|rub)$")
    risk: int = Field(50, ge=0, le=100)
    tickers: list[str] = Field(default_factory=list)
    method: str = Field("rule", pattern="^(rule|max_sharpe|min_vol|risk_parity|black_litterman)$")
    exclude: list[str] = Field(default_factory=list)  # tickers removed via the × on the result


class PresetRequest(BaseModel):
    """One-click ready-made portfolio by name."""
    name: str = Field(pattern="^(all_weather|three_fund|dividend)$")
    amount: float = Field(10000, ge=0)
    currency: str = Field("usd", pattern="^(usd|rub)$")


class TopUpRequest(BaseModel):
    """Allocate a fresh contribution across an existing portfolio's target
    weights, on top of positions the investor already holds."""
    weights: dict[str, float] = Field(default_factory=dict)
    amount: float = Field(gt=0)
    currency: str = Field("usd", pattern="^(usd|rub)$")


class Holding(BaseModel):
    ticker: str
    label: str
    asset_class: str
    weight: float      # 0..1
    amount: float      # target amount in the requested currency
    yield_pct: float = 0.0   # estimated annual income yield (0..1)
    price: float = 0.0       # current price per share (requested currency)
    shares: int = 0          # whole shares to buy within the budget
    commission: float = 0.0  # IBKR commission for this order


class Metrics(BaseModel):
    expected_return: float
    volatility: float
    sharpe: float
    var_95: float
    stress_99: float
    diversification_benefit: float
    income_yield: float = 0.0   # estimated annual portfolio income yield (0..1)


class Note(BaseModel):
    type: str              # warning | info | tip
    code: str              # stable key the frontend localises
    data: dict = {}        # parameters for the localised template
    text: str = ""         # English fallback


class PortfolioResponse(BaseModel):
    holdings: list[Holding]
    metrics: Metrics
    notes: list[Note]
    missing: list[str] = Field(default_factory=list)
    leftover_cash: float = 0.0     # cash left after shares + commissions
    total_commission: float = 0.0  # total IBKR commissions for the buy list
    as_of: str


# ---- Review (paid "rebalance / take-profit" feature) ----

class HoldingIn(BaseModel):
    ticker: str
    value: float = Field(ge=0)        # current money value of this holding
    target_weight: float = Field(ge=0, le=1)   # the weight it was built at


class ReviewRequest(BaseModel):
    currency: str = Field("usd", pattern="^(usd|rub)$")
    holdings: list[HoldingIn]
    drift_threshold: float = Field(0.05, ge=0.01, le=0.3)   # trigger band, in weight points
    max_weight: float = Field(0.35, ge=0.1, le=1.0)         # concentration cap
    risk_band_vol: Optional[float] = Field(None, ge=0)         # max acceptable annual volatility


class Action(BaseModel):
    ticker: str
    action: str            # take_profit | add | trim | hold | derisk
    reason_code: str       # stable key the frontend localises
    current_weight: float
    target_weight: float
    suggested_delta_value: float   # + add money / - sell money
    text: str = ""         # English fallback


class ReviewResponse(BaseModel):
    actions: list[Action]
    metrics: Metrics
    total_value: float
    notes: list[Note]
    missing: list[str] = Field(default_factory=list)
    as_of: str
