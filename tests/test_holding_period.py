from __future__ import annotations

import pandas as pd
import pytest

from ai_broker.backtesting.holding_period import analyze_holding_periods


def test_holding_periods_enter_next_open_and_exit_after_requested_sessions():
    dates = pd.date_range("2025-01-06", periods=5, freq="B", tz="UTC")
    signals = pd.DataFrame([
        {"date": date, "symbol": "AAA", "open": 100 + i, "close": 101 + i,
         "signal_action": "ENTER_LONG" if i == 0 else "HOLD"}
        for i, date in enumerate(dates)
    ])

    detail, summary = analyze_holding_periods(
        signals, horizons=(1, 2, 3), slippage_bps_per_side=0,
        commission_per_share=0,
    )

    assert detail["holding_days"].tolist() == [1, 2, 3]
    assert detail.iloc[0]["entry_date"] == dates[1]
    assert detail.iloc[0]["exit_date"] == dates[1]
    assert detail.iloc[1]["exit_date"] == dates[2]
    assert detail.iloc[2]["exit_date"] == dates[3]
    assert summary["observations"].tolist() == [1, 1, 1]


def test_holding_periods_skip_incomplete_forward_windows():
    dates = pd.date_range("2025-01-06", periods=2, freq="B", tz="UTC")
    signals = pd.DataFrame([
        {"date": dates[0], "symbol": "AAA", "open": 100, "close": 100,
         "signal_action": "ENTER_LONG"},
        {"date": dates[1], "symbol": "AAA", "open": 101, "close": 102,
         "signal_action": "HOLD"},
    ])

    detail, _ = analyze_holding_periods(signals, horizons=(1, 2))

    assert detail["holding_days"].tolist() == [1]


def test_holding_period_analysis_rejects_duplicate_rows():
    dates = pd.date_range("2025-01-06", periods=2, freq="B", tz="UTC")
    row = {"date": dates[0], "symbol": "AAA", "open": 100, "close": 100,
           "signal_action": "ENTER_LONG"}
    with pytest.raises(ValueError, match="duplicate"):
        analyze_holding_periods(pd.DataFrame([row, row]))
