from __future__ import annotations

import pandas as pd
import pytest

from ai_broker.backtesting.engine import run_backtest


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

