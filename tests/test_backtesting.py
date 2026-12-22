from __future__ import annotations

import pandas as pd
import pytest

from ai_broker.backtesting.engine import BacktestConfig, run_backtest
from ai_broker.risk.engine import RiskConfig


def sample_signals() -> pd.DataFrame:
    dates = pd.date_range("2025-01-01", periods=4, freq="B", tz="UTC")
    return pd.DataFrame([
        {"date": dates[0], "symbol": "AAA", "open": 100, "high": 102, "low": 99,
         "close": 101, "atr_14": 2, "signal_action": "ENTER_LONG"},
        {"date": dates[1], "symbol": "AAA", "open": 102, "high": 104, "low": 101,
         "close": 103, "atr_14": 2, "signal_action": "HOLD"},
        {"date": dates[2], "symbol": "AAA", "open": 104, "high": 105, "low": 103,
         "close": 104, "atr_14": 2, "signal_action": "EXIT_LONG"},
        {"date": dates[3], "symbol": "AAA", "open": 103, "high": 104, "low": 102,
         "close": 103, "atr_14": 2, "signal_action": "HOLD"},
    ])


def risk_limit_scenario() -> pd.DataFrame:
    """Four large positions lose value over several sessions; fifth entry is pending."""
    dates = pd.date_range("2025-01-06", periods=5, freq="B", tz="UTC")
    rows = []
    symbols = ("AAA", "BBB", "CCC", "DDD")
    closes = (100.0, 99.5, 98.5, 97.0, 94.0)
    for symbol in symbols:
        for index, date in enumerate(dates):
            price = closes[index]
            rows.append({
                "date": date, "symbol": symbol, "open": price, "high": price + 1,
                "low": price - 1, "close": price, "atr_14": 20,
                "signal_action": "ENTER_LONG" if index == 0 else "HOLD",
            })
    for index, date in enumerate(dates):
        price = closes[index]
        rows.append({
            "date": date, "symbol": "EEE", "open": price, "high": price + 1,
            "low": price - 1, "close": price, "atr_14": 20,
            "signal_action": "ENTER_LONG" if index == 3 else "HOLD",
        })
    return pd.DataFrame(rows)


def test_entry_and_exit_fill_after_signal_bar_and_costs_apply():
    equity, trades, metrics = run_backtest(sample_signals())
    assert len(trades) == 1
    assert trades.iloc[0]["entry_date"] == pd.Timestamp("2025-01-02", tz="UTC")
    assert trades.iloc[0]["exit_date"] == pd.Timestamp("2025-01-06", tz="UTC")
    assert trades.iloc[0]["exit_reason"] == "signal_exit"
    assert metrics["research_only"] is True
    assert metrics["final_equity"] > 100_000
    assert len(equity) == 4


def test_stop_loss_can_exit_on_intraday_low_with_gap_aware_fill():
    data = sample_signals()
    data.loc[2, ["open", "low"]] = [104, 97]
    _, trades, _ = run_backtest(data)
    assert trades.iloc[0]["exit_reason"] == "atr_stop"
    assert trades.iloc[0]["exit_price"] < 99


def test_empty_and_duplicate_data_are_rejected():
    with pytest.raises(ValueError, match="empty"):
        run_backtest(pd.DataFrame())
    data = sample_signals()
    with pytest.raises(ValueError, match="duplicate"):
        run_backtest(pd.concat([data, data.iloc[[0]]], ignore_index=True))


def test_missing_required_columns_are_rejected():
    with pytest.raises(ValueError, match="Missing backtest columns"):
        run_backtest(pd.DataFrame({"date": ["2025-01-01"]}))


def test_daily_loss_limit_blocks_new_entries_after_gap_stop():
    dates = pd.date_range("2025-01-06", periods=3, freq="B", tz="UTC")
    rows = [
        {"date": dates[0], "symbol": "AAA", "open": 100, "high": 101,
         "low": 99, "close": 100, "atr_14": 2, "signal_action": "ENTER_LONG"},
        {"date": dates[1], "symbol": "AAA", "open": 100, "high": 101,
         "low": 99, "close": 100, "atr_14": 2, "signal_action": "HOLD"},
        {"date": dates[2], "symbol": "AAA", "open": 85, "high": 87,
         "low": 83, "close": 85, "atr_14": 2, "signal_action": "HOLD"},
        {"date": dates[0], "symbol": "BBB", "open": 50, "high": 51,
         "low": 49, "close": 50, "atr_14": 1, "signal_action": "HOLD"},
        {"date": dates[1], "symbol": "BBB", "open": 50, "high": 51,
         "low": 49, "close": 50, "atr_14": 1, "signal_action": "ENTER_LONG"},
        {"date": dates[2], "symbol": "BBB", "open": 50, "high": 51,
         "low": 49, "close": 50, "atr_14": 1, "signal_action": "HOLD"},
    ]
    _, trades, _ = run_backtest(pd.DataFrame(rows))
    assert trades["symbol"].tolist() == ["AAA"]
    assert trades.iloc[0]["exit_reason"] == "atr_stop"


def test_weekly_loss_limit_blocks_new_entries_after_accumulated_losses():
    risk = RiskConfig(
        risk_per_trade_pct=0.10,
        max_position_pct=0.25,
        max_open_positions=5,
        max_total_planned_risk_pct=0.50,
        daily_loss_limit_pct=0.02,
        weekly_loss_limit_pct=0.025,
        drawdown_review_pct=0.20,
    )
    _, trades, _ = run_backtest(
        risk_limit_scenario(), BacktestConfig(risk=risk)
    )
    assert set(trades["symbol"]) == {"AAA", "BBB", "CCC", "DDD"}
    assert "EEE" not in trades["symbol"].tolist()
    assert (trades["exit_reason"] == "end_of_test").all()


def test_drawdown_threshold_blocks_new_entries():
    risk = RiskConfig(
        risk_per_trade_pct=0.10,
        max_position_pct=0.25,
        max_open_positions=5,
        max_total_planned_risk_pct=0.50,
        daily_loss_limit_pct=0.20,
        weekly_loss_limit_pct=0.20,
        drawdown_review_pct=0.025,
    )
    _, trades, _ = run_backtest(
        risk_limit_scenario(), BacktestConfig(risk=risk)
    )
    assert set(trades["symbol"]) == {"AAA", "BBB", "CCC", "DDD"}
    assert "EEE" not in trades["symbol"].tolist()


def test_end_of_test_liquidation_includes_exit_costs_and_final_drawdown():
    dates = pd.date_range("2025-01-06", periods=2, freq="B", tz="UTC")
    data = pd.DataFrame([
        {"date": dates[0], "symbol": "AAA", "open": 100, "high": 101,
         "low": 99, "close": 100, "atr_14": 2, "signal_action": "ENTER_LONG"},
        {"date": dates[1], "symbol": "AAA", "open": 100, "high": 101,
         "low": 97, "close": 90, "atr_14": 2, "signal_action": "HOLD"},
    ])
    equity, trades, metrics = run_backtest(data)
    trade = trades.iloc[0]
    assert trade["exit_reason"] == "end_of_test"
    assert trade["exit_price"] < 90
    assert equity.iloc[-1]["open_positions"] == 0
    assert equity.iloc[-1]["cash"] == pytest.approx(metrics["final_equity"])
    assert equity.iloc[-1]["equity"] == pytest.approx(metrics["final_equity"])
    assert metrics["final_equity"] < 100_000
    assert metrics["max_drawdown_pct"] > 0
    assert trade["pnl"] == pytest.approx(metrics["final_equity"] - 100_000)


def test_cash_constraint_prevents_overcommitting_available_cash():
    dates = pd.date_range("2025-01-06", periods=2, freq="B", tz="UTC")
    rows = []
    for symbol in ("AAA", "BBB"):
        for index, date in enumerate(dates):
            rows.append({
                "date": date, "symbol": symbol, "open": 100, "high": 101,
                "low": 99, "close": 100, "atr_14": 1,
                "signal_action": "ENTER_LONG" if index == 0 else "HOLD",
            })
    risk = RiskConfig(
        risk_per_trade_pct=1.0, max_position_pct=1.0, max_open_positions=5,
        max_total_planned_risk_pct=1.0, daily_loss_limit_pct=0.1,
        weekly_loss_limit_pct=0.2, drawdown_review_pct=0.5,
    )
    equity, trades, _ = run_backtest(
        pd.DataFrame(rows), BacktestConfig(initial_equity=1_000, risk=risk)
    )
    assert equity["cash"].min() >= -1e-8
    assert equity.iloc[-1]["cash"] >= 0
    assert trades["quantity"].sum() <= 9


def test_explicit_benchmark_is_used_instead_of_universe_mean():
    data = sample_signals()
    benchmark = pd.DataFrame({
        "date": pd.date_range("2025-01-01", periods=4, freq="B", tz="UTC"),
        "close": [100, 101, 102, 110],
    })
    _, _, metrics = run_backtest(data, benchmark=benchmark)
    assert metrics["benchmark_return_pct"] == pytest.approx(10.0)


def test_walk_forward_splits_are_chronological_and_non_overlapping():
    from ai_broker.backtesting.walk_forward import make_walk_forward_splits

    dates = pd.Series(pd.date_range("2025-01-01", periods=12, freq="B", tz="UTC"))
    folds = make_walk_forward_splits(dates, train_sessions=6, test_sessions=2)
    assert len(folds) == 3
    assert folds[0].train_end < folds[0].test_start
    assert folds[0].test_end < folds[1].test_start
    assert folds[-1].test_end == dates.iloc[-1]


def test_walk_forward_rejects_insufficient_history():
    from ai_broker.backtesting.walk_forward import make_walk_forward_splits

    dates = pd.Series(pd.date_range("2025-01-01", periods=5, freq="B", tz="UTC"))
    with pytest.raises(ValueError, match="Not enough"):
        make_walk_forward_splits(dates, train_sessions=4, test_sessions=2)


def corporate_action_scenario() -> pd.DataFrame:
    dates = pd.date_range("2025-01-06", periods=3, freq="B", tz="UTC")
    return pd.DataFrame([
        {"date": dates[0], "symbol": "AAA", "open": 100, "high": 101,
         "low": 99, "close": 100, "atr_14": 2, "signal_action": "ENTER_LONG"},
        {"date": dates[1], "symbol": "AAA", "open": 100, "high": 101,
         "low": 99, "close": 100, "atr_14": 2, "signal_action": "HOLD"},
        {"date": dates[2], "symbol": "AAA", "open": 50, "high": 51,
         "low": 49, "close": 50, "atr_14": 1, "signal_action": "HOLD"},
    ])


def test_split_adjusts_position_quantity_and_cost_basis():
    actions = pd.DataFrame([{
        "date": pd.Timestamp("2025-01-08", tz="UTC"),
        "symbol": "AAA",
        "dividend": 0.0,
        "stock_split": 2.0,
    }])
    _, trades, _ = run_backtest(
        corporate_action_scenario(), corporate_actions=actions
    )

    assert trades.iloc[0]["quantity"] == 198
    assert trades.iloc[0]["entry_price"] == pytest.approx(100.0 * 1.0005 / 2)
    assert trades.iloc[0]["exit_price"] == pytest.approx(50.0, rel=0.001)


def test_dividend_is_credited_to_cash_for_shares_held_before_ex_date():
    data = corporate_action_scenario()
    dividend = pd.DataFrame([{
        "date": pd.Timestamp("2025-01-08", tz="UTC"),
        "symbol": "AAA",
        "dividend": 1.0,
        "stock_split": 0.0,
    }])
    _, _, with_dividend = run_backtest(data, corporate_actions=dividend)
    _, _, without_dividend = run_backtest(data)

    assert with_dividend["final_equity"] - without_dividend["final_equity"] == (
        pytest.approx(99.0)
    )


def test_corporate_actions_reject_duplicate_symbol_date_rows():
    actions = pd.DataFrame([
        {"date": "2025-01-08", "symbol": "AAA", "dividend": 1, "stock_split": 0},
        {"date": "2025-01-08", "symbol": "AAA", "dividend": 0, "stock_split": 2},
    ])
    with pytest.raises(ValueError, match="duplicate"):
        run_backtest(corporate_action_scenario(), corporate_actions=actions)


def test_benchmark_metric_is_null_when_no_benchmark_is_supplied():
    _, _, metrics = run_backtest(sample_signals())
    assert metrics["benchmark_return_pct"] is None


def test_raw_execution_bars_override_adjusted_prices_and_scale_atr():
    signals = sample_signals()
    execution = signals[
        ["date", "symbol", "open", "high", "low", "close"]
    ].copy()
    for column in ("open", "high", "low", "close"):
        execution[column] = execution[column] * 2

    _, trades, _ = run_backtest(signals, execution_bars=execution)

    assert trades.iloc[0]["entry_price"] == pytest.approx(204.0 * 1.0005)
    assert trades.iloc[0]["exit_price"] == pytest.approx(206.0 * 0.9995)


@pytest.mark.parametrize(
    ("holding_sessions", "expected_exit"),
    [
        (1, "2025-01-03"),
        (2, "2025-01-06"),
    ],
)
def test_time_exit_closes_at_open_after_full_holding_sessions(
    holding_sessions, expected_exit
):
    _, trades, _ = run_backtest(
        sample_signals(),
        BacktestConfig(max_holding_sessions=holding_sessions),
    )

    assert len(trades) == 1
    assert trades.iloc[0]["exit_reason"] == "time_exit"
    assert trades.iloc[0]["exit_date"] == pd.Timestamp(expected_exit, tz="UTC")


def test_time_exit_requires_positive_holding_sessions():
    with pytest.raises(ValueError, match="at least one"):
        run_backtest(
            sample_signals(),
            BacktestConfig(max_holding_sessions=0),
        )
