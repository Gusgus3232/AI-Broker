from __future__ import annotations

import pytest

from ai_broker.risk.engine import OpenPosition, RiskConfig, evaluate_entry


def test_sizes_position_by_risk_and_position_value_caps():
    decision = evaluate_entry(
        symbol="aapl", entry_price=100, stop_price=95, equity=100_000
    )
    assert decision.approved
    assert decision.symbol == "AAPL"
    assert decision.quantity == 100
    assert decision.estimated_position_value == 10_000
    assert decision.estimated_planned_risk == 500


def test_rejects_stop_at_or_above_entry():
    decision = evaluate_entry(
        symbol="AAPL", entry_price=100, stop_price=100, equity=100_000
    )
    assert not decision.approved
    assert "stop_must_be_below_entry" in decision.reasons


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("daily_loss_pct", 0.01, "daily_loss_limit_reached"),
        ("weekly_loss_pct", 0.025, "weekly_loss_limit_reached"),
        ("drawdown_pct", 0.08, "drawdown_review_threshold_reached"),
    ],
)
def test_shutdown_thresholds_block_entries(field, value, reason):
    decision = evaluate_entry(
        symbol="AAPL", entry_price=100, stop_price=95, equity=100_000,
        **{field: value},
    )
    assert not decision.approved
    assert reason in decision.reasons


def test_rejects_duplicate_symbol_and_position_count_limit():
    positions = (OpenPosition("AAPL", 10, 100, 95),)
    duplicate = evaluate_entry(
        symbol="aapl", entry_price=100, stop_price=95, equity=100_000,
        positions=positions,
    )
    assert "symbol_already_open" in duplicate.reasons

    full = tuple(OpenPosition(f"S{i}", 1, 10, 9) for i in range(5))
    decision = evaluate_entry(
        symbol="NEW", entry_price=100, stop_price=95, equity=100_000,
        positions=full,
    )
    assert "max_open_positions_reached" in decision.reasons


def test_aggregate_risk_limit_reduces_size_or_blocks():
    positions = (OpenPosition("MSFT", 300, 100, 95),)
    decision = evaluate_entry(
        symbol="AAPL", entry_price=100, stop_price=95, equity=100_000,
        positions=positions,
    )
    assert not decision.approved
    assert "aggregate_planned_risk_limit_reached" in decision.reasons


def test_invalid_numeric_inputs_are_rejected():
    decision = evaluate_entry(
        symbol="AAPL", entry_price=float("nan"), stop_price=95, equity=100_000
    )
    assert not decision.approved
    assert "prices_and_equity_must_be_positive_finite" in decision.reasons


def test_custom_config_is_applied():
    config = RiskConfig(risk_per_trade_pct=0.01, max_position_pct=0.05)
    decision = evaluate_entry(
        symbol="AAPL", entry_price=100, stop_price=95, equity=100_000,
        config=config,
    )
    assert decision.approved
    assert decision.quantity == 50
