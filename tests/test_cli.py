from __future__ import annotations

import pandas as pd
import pytest

from ai_broker.cli import exclude_symbols


def test_exclude_symbols_filters_signals_execution_bars_and_actions():
    signals = pd.DataFrame({
        "symbol": ["AAPL", "NVDA", "MSFT"],
        "signal_action": ["HOLD", "ENTER_LONG", "HOLD"],
    })
    execution = pd.DataFrame({
        "symbol": ["AAPL", "NVDA", "MSFT"],
        "close": [100.0, 200.0, 300.0],
    })
    actions = pd.DataFrame({
        "symbol": ["AAPL", "NVDA"],
        "dividend": [1.0, 2.0],
    })

    filtered_signals, filtered_execution, filtered_actions = exclude_symbols(
        signals, execution, actions, [" nvda "]
    )

    assert filtered_signals["symbol"].tolist() == ["AAPL", "MSFT"]
    assert filtered_execution["symbol"].tolist() == ["AAPL", "MSFT"]
    assert filtered_actions["symbol"].tolist() == ["AAPL"]


def test_exclude_symbols_rejects_unknown_symbols():
    signals = pd.DataFrame({"symbol": ["AAPL"]})

    with pytest.raises(ValueError, match="not found"):
        exclude_symbols(signals, None, None, ["NVDA"])


def test_exclude_symbols_rejects_removing_entire_universe():
    signals = pd.DataFrame({"symbol": ["AAPL"]})

    with pytest.raises(ValueError, match="leaves no signal data"):
        exclude_symbols(signals, None, None, ["AAPL"])
