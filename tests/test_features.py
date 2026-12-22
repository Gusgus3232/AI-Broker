from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from ai_broker.features.technical import build_features


def make_bars(rows: int = 25) -> pd.DataFrame:
    dates = pd.date_range("2025-01-01", periods=rows, freq="B", tz="UTC")
    records = []
    for symbol, base in (("AAPL", 100.0), ("MSFT", 200.0)):
        for index, date in enumerate(dates):
            close = base + index
            records.append(
                {
                    "date": date,
                    "symbol": symbol,
                    "open": close - 0.5,
                    "high": close + 1.0,
                    "low": close - 1.0,
                    "close": close,
                    "volume": 1_000 + index * 10,
                }
            )
    return pd.DataFrame(records)


def test_features_are_calculated_per_symbol_and_sorted():
    bars = make_bars()
    result = build_features(bars.sample(frac=1, random_state=7))

    assert result.groupby("symbol").size().to_dict() == {"AAPL": 25, "MSFT": 25}
    assert result.groupby("symbol")["date"].apply(
        lambda dates: dates.is_monotonic_increasing
    ).all()
    assert result.groupby("symbol")["daily_return"].first().isna().all()
    assert result.groupby("symbol")["sma_5"].nth(3).isna().all()
    assert result.groupby("symbol")["sma_5"].nth(4).notna().all()


def test_momentum_and_moving_average_use_trailing_data_only():
    result = build_features(make_bars(25))
    aapl = result[result["symbol"] == "AAPL"].reset_index(drop=True)

    assert aapl.loc[4, "sma_5"] == pytest.approx(102.0)
    assert aapl.loc[5, "momentum_5"] == pytest.approx(5 / 100)
    assert aapl.loc[19, "relative_volume_20"] > 0
    assert aapl.loc[19, "atr_14"] > 0
    assert np.isnan(aapl.loc[18, "volatility_20"])
    assert np.isfinite(aapl.loc[20, "volatility_20"])


def test_feature_builder_rejects_duplicate_keys():
    bars = make_bars(2)
    bars.loc[1, "date"] = bars.loc[0, "date"]
    bars.loc[1, "symbol"] = bars.loc[0, "symbol"]

    with pytest.raises(ValueError, match="duplicate"):
        build_features(bars)


def test_feature_builder_rejects_missing_columns():
    with pytest.raises(ValueError, match="Missing required columns"):
        build_features(pd.DataFrame({"date": ["2025-01-01"]}))
