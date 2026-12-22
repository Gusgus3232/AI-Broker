"""Independent pre-trade risk checks; this module never submits orders."""
from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class RiskConfig:
    risk_per_trade_pct: float = 0.005
    max_position_pct: float = 0.10
    max_open_positions: int = 5
    max_total_planned_risk_pct: float = 0.02
    daily_loss_limit_pct: float = 0.01
    weekly_loss_limit_pct: float = 0.025
    drawdown_review_pct: float = 0.08


@dataclass(frozen=True)
class OpenPosition:
    symbol: str
    quantity: int
    entry_price: float
    stop_price: float

    @property
    def market_value(self) -> float:
        return self.quantity * self.entry_price

    @property
    def planned_risk(self) -> float:
        return self.quantity * max(self.entry_price - self.stop_price, 0.0)


@dataclass(frozen=True)
class RiskDecision:
    approved: bool
    symbol: str
    quantity: int
    estimated_position_value: float
    estimated_planned_risk: float
    reasons: tuple[str, ...]


def _positive_finite(value: float) -> bool:
    return math.isfinite(value) and value > 0


def evaluate_entry(
    *,
    symbol: str,
    entry_price: float,
    stop_price: float,
    equity: float,
    positions: tuple[OpenPosition, ...] = (),
    daily_loss_pct: float = 0.0,
    weekly_loss_pct: float = 0.0,
    drawdown_pct: float = 0.0,
    config: RiskConfig = RiskConfig(),
) -> RiskDecision:
    """Size and gate one hypothetical long entry using current portfolio state."""
    normalized_symbol = symbol.strip().upper()
    reasons: list[str] = []
    values = (entry_price, stop_price, equity)
    if not normalized_symbol:
        reasons.append("invalid_symbol")
    if not all(_positive_finite(value) for value in values):
        reasons.append("prices_and_equity_must_be_positive_finite")
    if _positive_finite(entry_price) and _positive_finite(stop_price):
        if stop_price >= entry_price:
            reasons.append("stop_must_be_below_entry")
    for name, value in (
        ("daily_loss_pct", daily_loss_pct),
        ("weekly_loss_pct", weekly_loss_pct),
        ("drawdown_pct", drawdown_pct),
    ):
        if not math.isfinite(value) or value < 0:
            reasons.append(f"invalid_{name}")
    if reasons:
        return RiskDecision(False, normalized_symbol, 0, 0.0, 0.0, tuple(reasons))

    if any(position.symbol.upper() == normalized_symbol for position in positions):
        reasons.append("symbol_already_open")
    if len(positions) >= config.max_open_positions:
        reasons.append("max_open_positions_reached")
    if daily_loss_pct >= config.daily_loss_limit_pct:
        reasons.append("daily_loss_limit_reached")
    if weekly_loss_pct >= config.weekly_loss_limit_pct:
        reasons.append("weekly_loss_limit_reached")
    if drawdown_pct >= config.drawdown_review_pct:
        reasons.append("drawdown_review_threshold_reached")

    risk_budget = equity * config.risk_per_trade_pct
    risk_per_share = entry_price - stop_price
    quantity_by_risk = math.floor(risk_budget / risk_per_share)
    position_cap = equity * config.max_position_pct
    quantity_by_value = math.floor(position_cap / entry_price)
    quantity = min(quantity_by_risk, quantity_by_value)
    if quantity < 1:
        reasons.append("minimum_one_share_exceeds_risk_or_position_cap")

    current_risk = sum(position.planned_risk for position in positions)
    total_risk_cap = equity * config.max_total_planned_risk_pct
    if current_risk >= total_risk_cap:
        reasons.append("aggregate_planned_risk_limit_reached")
    else:
        remaining_risk = total_risk_cap - current_risk
        quantity = min(quantity, math.floor(remaining_risk / risk_per_share))
        if quantity < 1 and "minimum_one_share_exceeds_risk_or_position_cap" not in reasons:
            reasons.append("aggregate_planned_risk_limit_would_be_exceeded")

    value = quantity * entry_price
    planned_risk = quantity * risk_per_share
    return RiskDecision(
        not reasons,
        normalized_symbol,
        quantity if not reasons else 0,
        value if not reasons else 0.0,
        planned_risk if not reasons else 0.0,
        tuple(reasons) if reasons else ("all_pre_trade_checks_passed",),
    )
