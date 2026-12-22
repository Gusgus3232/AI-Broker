from __future__ import annotations

import pandas as pd
import pytest

from ai_broker.strategies.momentum_volume import generate_signals


def make_features() -> pd.DataFrame:
    dates = pd.date_range("2025-01-01", periods=6, freq="B", tz="UTC")
    rows = []
    for symbol, offset in (("AAPL", 0), ("MSFT", 100)):
        for date in dates:
            rows.append(
                {
                    "date": date,
                    "symbol": symbol,
                    "close": 110.0 + offset,
                    "sma_10": 105.0 + offset,
                    "sma_20": 100.0 + offset,
                    "momentum_5": 0.05,
                    "momentum_20": 0.10,
                    "relative_volume_20": 1.8,
                }
            )
    return pd.DataFrame(rows)


def test_strategy_enters_once_and_exits_on_close_below_sma10():
    features = make_features()
    first_date = features["date"].min()
    features.loc[
        (features["symbol"] == "AAPL") & (features["date"] == first_date),
        "sma_10",
    ] = 111.0
    exit_date = features["date"].drop_duplicates().sort_values().iloc[3]
    features.loc[
        (features["symbol"] == "AAPL") & (features["date"] == exit_date),
        "close",
    ] = 104.0

    result = generate_signals(features)
    aapl = result[result["symbol"] == "AAPL"].reset_index(drop=True)

    assert aapl["signal_action"].tolist() == [
        "ENTER_LONG",
        "HOLD",
        "HOLD",
        "EXIT_LONG",
        "ENTER_LONG",
        "HOLD",
    ]
    assert aapl.loc[0, "execution_timing"] == "next_session_open"
    assert aapl.loc[3, "signal_reason"] == "close_below_sma_10"
    assert aapl.loc[3, "position_state_after_signal"] == "FLAT"


def test_symbols_have_independent_position_state():
    features = make_features()
    first_date = features["date"].min()
    features.loc[
        (features["symbol"] == "AAPL") & (features["date"] == first_date),
        "relative_volume_20",
    ] = 1.0

    result = generate_signals(features)
    first_day = result[result["date"] == first_date].set_index("symbol")

    assert first_day.loc["AAPL", "signal_action"] == "HOLD"
    assert first_day.loc["MSFT", "signal_action"] == "ENTER_LONG"


def test_future_rows_do_not_change_prior_signals():
    features = make_features()
    original = generate_signals(features)
    changed = features.copy()
    last_date = changed["date"].max()
    changed.loc[changed["date"] == last_date, "relative_volume_20"] = 0.1
    revised = generate_signals(changed)

    columns = ["date", "symbol", "signal_action", "signal_reason"]
    cutoff = changed["date"] < last_date
    pd.testing.assert_frame_equal(
        original.loc[cutoff, columns].reset_index(drop=True),
        revised.loc[cutoff, columns].reset_index(drop=True),
    )


def test_strategy_rejects_duplicate_symbol_date():
    features = make_features()
    duplicate = pd.concat([features, features.iloc[[0]]], ignore_index=True)

    with pytest.raises(ValueError, match="duplicate"):
        generate_signals(duplicate)


def test_strategy_rejects_missing_features():
    with pytest.raises(ValueError, match="Missing required feature columns"):
        generate_signals(pd.DataFrame({"date": ["2025-01-01"]}))


def test_execution_feedback_reconciles_rejected_entry_before_next_signal():
    features = make_features()
    dates = features["date"].drop_duplicates().sort_values().tolist()
    feedback = pd.DataFrame([{
        "date": dates[1],
        "symbol": "AAPL",
        "in_position": False,
    }])

    result = generate_signals(features, execution_feedback=feedback)
    aapl = result[result["symbol"] == "AAPL"].reset_index(drop=True)

    assert aapl.loc[0, "signal_action"] == "ENTER_LONG"
    assert aapl.loc[1, "signal_action"] == "ENTER_LONG"
    assert aapl.loc[1, "position_state_after_signal"] == "LONG"


def test_execution_feedback_rejects_duplicate_symbol_date_rows():
    features = make_features()
    date = features["date"].min()
    feedback = pd.DataFrame([
        {"date": date, "symbol": "AAPL", "in_position": False},
        {"date": date, "symbol": "AAPL", "in_position": True},
    ])

    with pytest.raises(ValueError, match="duplicate"):
        generate_signals(features, execution_feedback=feedback)
