"""Portfolio review — rule-based rebalancing and take-profit signals.

The paid "monitoring" feature. Given a portfolio's current holdings (their
money value and the target weight each was built at), it emits deterministic
actions: take profit on what has run up past its target, add to what has
lagged, trim what has grown too concentrated, and flag when overall risk has
drifted above the chosen band. No prediction, no AI — just discipline on fresh
data, fully explainable.
"""
from __future__ import annotations


def current_weights(holdings: list[dict]) -> tuple[dict[str, float], float]:
    """{ticker: current weight} and the total value."""
    total = sum(h["value"] for h in holdings) or 1.0
    return {h["ticker"].upper(): h["value"] / total for h in holdings}, total


def compute_actions(holdings: list[dict], total_value: float,
                    drift_threshold: float, max_weight: float) -> list[dict]:
    """Drift-based rebalancing actions, one per holding."""
    cur, _ = current_weights(holdings)
    actions = []
    for h in holdings:
        t = h["ticker"].upper()
        cw = cur[t]
        tw = h["target_weight"]
        delta = cw - tw                      # + means grown above target
        move_value = -delta * total_value    # + add money, - sell money

        if cw > max_weight:
            action, code = "trim", "concentration"
        elif delta > drift_threshold:
            action, code = "take_profit", "drifted_up"
        elif delta < -drift_threshold:
            action, code = "add", "drifted_down"
        else:
            action, code = "hold", "on_target"

        text = {
            "concentration": f"{t} is {cw*100:.0f}% of the portfolio (cap {max_weight*100:.0f}%). Trim it.",
            "drifted_up": f"{t} grew to {cw*100:.0f}% vs target {tw*100:.0f}%. Consider taking profit.",
            "drifted_down": f"{t} fell to {cw*100:.0f}% vs target {tw*100:.0f}%. Consider adding.",
            "on_target": f"{t} is near its target ({cw*100:.0f}%). Hold.",
        }[code]

        actions.append({
            "ticker": t, "action": action, "reason_code": code,
            "current_weight": round(cw, 4), "target_weight": round(tw, 4),
            "suggested_delta_value": round(move_value, 2), "text": text,
        })
    # Most actionable first: take_profit / trim / add before hold.
    order = {"trim": 0, "take_profit": 1, "add": 2, "hold": 3, "derisk": 0}
    actions.sort(key=lambda a: (order.get(a["action"], 9), -abs(a["current_weight"] - a["target_weight"])))
    return actions


def risk_band_note(vol: float, risk_band_vol: float | None) -> dict | None:
    """If current volatility has drifted above the chosen band, advise de-risking."""
    if risk_band_vol is None or vol <= risk_band_vol:
        return None
    return {
        "type": "warning", "code": "risk_band_breach",
        "data": {"vol": round(vol, 4), "band": round(risk_band_vol, 4)},
        "text": f"Portfolio volatility {vol*100:.1f}% is above your {risk_band_vol*100:.0f}% band. "
                f"Shift some weight from the riskiest holdings into bonds or gold.",
    }
