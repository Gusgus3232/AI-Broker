"""CSV ingestion and validation for daily OHLCV market bars."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS = ("date", "symbol", "open", "high", "low", "close", "volume")
PRICE_COLUMNS = ("open", "high", "low", "close")

class MarketDataError(ValueError):
    """Raised when market data is missing or fails validation."""

@dataclass(frozen=True)
class ValidationReport:
    rows: int
    symbols: int
    first_date: str
    last_date: str

def load_and_validate_csv(path: str | Path) -> tuple[pd.DataFrame, ValidationReport]:
    source = Path(path)
    if not source.is_file():
        raise MarketDataError(f"Input CSV does not exist: {source}")
    try:
        frame = pd.read_csv(source)
    except Exception as exc:
        raise MarketDataError(f"Could not read CSV: {exc}") from exc
    frame.columns = [str(column).strip().lower() for column in frame.columns]
    missing = sorted(set(REQUIRED_COLUMNS) - set(frame.columns))
    if missing:
        raise MarketDataError(f"Missing required columns: {', '.join(missing)}")
    frame = frame.loc[:, REQUIRED_COLUMNS].copy()
    if frame.empty:
        raise MarketDataError("CSV contains no market-data rows.")
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce", utc=True)
    frame["symbol"] = frame["symbol"].astype("string").str.strip().str.upper()
    for column in (*PRICE_COLUMNS, "volume"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    if frame.isna().any().any():
        bad = ", ".join(frame.columns[frame.isna().any()].tolist())
        raise MarketDataError(f"Missing or unparseable values in: {bad}")
    if (frame["symbol"] == "").any():
        raise MarketDataError("Symbol values cannot be blank.")
    if (frame[list(PRICE_COLUMNS)] <= 0).any().any():
        raise MarketDataError("OHLC prices must all be greater than zero.")
    if (frame["volume"] < 0).any():
        raise MarketDataError("Volume cannot be negative.")
    invalid = ((frame["high"] < frame[["open", "close", "low"]].max(axis=1))
               | (frame["low"] > frame[["open", "close", "high"]].min(axis=1)))
    if invalid.any():
        raise MarketDataError(f"Invalid OHLC relationships in {int(invalid.sum())} row(s).")
    duplicates = frame.duplicated(subset=["symbol", "date"], keep=False)
    if duplicates.any():
        count = int(duplicates.sum())
        raise MarketDataError(
            f"Found {count} rows with duplicate symbol/date keys."
        )
    frame = frame.sort_values(["symbol", "date"], kind="stable").reset_index(drop=True)
    report = ValidationReport(rows=len(frame), symbols=int(frame["symbol"].nunique()),
        first_date=frame["date"].min().isoformat(), last_date=frame["date"].max().isoformat())
    return frame, report

def import_csv(input_path: str | Path, output_path: str | Path) -> ValidationReport:
    frame, report = load_and_validate_csv(input_path)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(destination, index=False, date_format="%Y-%m-%dT%H:%M:%S%z")
    return report
