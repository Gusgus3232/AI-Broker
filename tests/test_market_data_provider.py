from __future__ import annotations

import pandas as pd
import pytest

from ai_broker.data.csv_bars import MarketDataError
from ai_broker.data.yahoo_history import (
    download_daily_bars,
    normalize_adjusted_bars,
    normalize_history,
)


def provider_frame() -> pd.DataFrame:
    index = pd.date_range("2024-01-02", periods=3, freq="B")
    return pd.DataFrame({
        "Open": [10.0, 11.0, 12.0], "High": [11.0, 12.0, 13.0],
        "Low": [9.0, 10.0, 11.0], "Close": [10.0, 11.0, 12.0],
        "Adj Close": [9.0, 10.0, 11.0], "Volume": [100, 110, 120],
        "Dividends": [0.0, 0.5, 0.0], "Stock Splits": [0.0, 0.0, 2.0],
    }, index=index)


def test_normalize_preserves_raw_ohlc_and_separate_actions():
    bars, actions = normalize_history(provider_frame(), ["AAA"])
    assert bars.loc[0, "close"] == pytest.approx(10.0)
    assert bars.loc[1, "open"] == pytest.approx(11.0)
    assert len(actions) == 2
    assert set(actions["symbol"]) == {"AAA"}


def test_normalize_handles_multi_ticker_columns():
    raw = pd.concat({"AAA": provider_frame(), "BBB": provider_frame()}, axis=1)
    bars, _ = normalize_history(raw, ["AAA", "BBB"])
    assert bars["symbol"].nunique() == 2
    assert len(bars) == 6


def test_download_writes_bars_actions_and_provenance(tmp_path):
    def fake_downloader(**kwargs):
        assert kwargs["auto_adjust"] is False
        assert kwargs["actions"] is True
        return provider_frame()

    output = tmp_path / "bars.csv"
    actions = tmp_path / "actions.csv"
    metadata = tmp_path / "metadata.json"
    adjusted = tmp_path / "adjusted.csv"
    result = download_daily_bars(
        ["aaa"], "2024-01-01", "2024-02-01", output, actions, metadata,
        downloader=fake_downloader, adjusted_output=adjusted,
    )
    assert result["rows"] == 3
    assert output.exists() and actions.exists() and metadata.exists()
    assert adjusted.exists()
    saved = pd.read_csv(output)
    assert list(saved.columns) == ["date", "symbol", "open", "high", "low", "close", "volume"]


def test_rejects_empty_ticker_list_and_bad_date_range(tmp_path):
    with pytest.raises(MarketDataError, match="at least one"):
        download_daily_bars([], "2024-01-01", "2024-02-01", tmp_path / "b.csv",
                            tmp_path / "a.csv", tmp_path / "m.json")
    with pytest.raises(MarketDataError, match="earlier"):
        download_daily_bars(["AAA"], "2024-02-01", "2024-01-01", tmp_path / "b.csv",
                            tmp_path / "a.csv", tmp_path / "m.json")


def test_adjusted_research_bars_are_exported_separately_from_raw_bars():
    adjusted = normalize_adjusted_bars(provider_frame(), ["AAA"])
    raw, _ = normalize_history(provider_frame(), ["AAA"])

    assert raw.loc[0, "close"] == pytest.approx(10.0)
    assert adjusted.loc[0, "close"] == pytest.approx(9.0)
