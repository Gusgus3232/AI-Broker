from pathlib import Path

import pandas as pd
import pytest

from ai_broker.data.csv_bars import MarketDataError, import_csv, load_and_validate_csv


def row(**overrides):
    value = {"date":"2025-01-02","symbol":"aapl","open":100,"high":105,
             "low":99,"close":103,"volume":1000}
    value.update(overrides)
    return value

def write_csv(path: Path, rows: list[dict]) -> None:
    pd.DataFrame(rows).to_csv(path, index=False)

def test_valid_csv_is_normalized_and_sorted(tmp_path):
    source = tmp_path / "bars.csv"
    write_csv(source, [row(date="2025-01-03"), row(date="2025-01-02")])
    frame, report = load_and_validate_csv(source)
    assert list(frame["symbol"]) == ["AAPL", "AAPL"]
    assert frame["date"].is_monotonic_increasing
    assert report.rows == 2 and report.symbols == 1

def test_missing_required_column_is_rejected(tmp_path):
    source = tmp_path / "bars.csv"
    write_csv(source, [{"date":"2025-01-02","symbol":"AAPL"}])
    with pytest.raises(MarketDataError, match="Missing required columns"):
        load_and_validate_csv(source)

def test_invalid_ohlc_is_rejected(tmp_path):
    source = tmp_path / "bars.csv"
    write_csv(source, [row(high=98)])
    with pytest.raises(MarketDataError, match="Invalid OHLC"):
        load_and_validate_csv(source)

def test_duplicate_symbol_date_is_rejected(tmp_path):
    source = tmp_path / "bars.csv"
    write_csv(source, [row(), row()])
    with pytest.raises(MarketDataError, match="duplicate"):
        load_and_validate_csv(source)

def test_import_writes_normalized_csv(tmp_path):
    source = tmp_path / "source.csv"
    output = tmp_path / "processed" / "bars.csv"
    write_csv(source, [row()])
    report = import_csv(source, output)
    assert output.is_file()
    assert report.rows == 1
    assert pd.read_csv(output).iloc[0]["symbol"] == "AAPL"
