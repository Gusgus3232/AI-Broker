"""Yahoo Finance daily history adapter (unofficial; research use only)."""
from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from ai_broker.data.csv_bars import MarketDataError, load_and_validate_csv

PROVIDER = "Yahoo Finance via yfinance (unofficial adapter)"


def _ticker_slice(downloaded: pd.DataFrame, symbol: str) -> pd.DataFrame:
    frame = downloaded
    if isinstance(frame.columns, pd.MultiIndex):
        for level in range(frame.columns.nlevels):
            if symbol in frame.columns.get_level_values(level):
                frame = frame.xs(symbol, axis=1, level=level, drop_level=True)
                break
        if isinstance(frame.columns, pd.MultiIndex):
            raise MarketDataError(f"Could not identify downloaded columns for {symbol}.")
    frame = frame.copy()
    frame.columns = [str(column).strip().lower().replace(" ", "_") for column in frame.columns]
    return frame


def normalize_history(
    downloaded: pd.DataFrame,
    symbols: Sequence[str],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Convert yfinance output to raw OHLCV plus a separate action ledger."""
    bars: list[pd.DataFrame] = []
    actions: list[dict] = []
    for symbol in symbols:
        ticker = _ticker_slice(downloaded, symbol)
        required = {"open", "high", "low", "close", "volume"}
        missing = sorted(required - set(ticker.columns))
        if missing:
            raise MarketDataError(
                f"{symbol}: provider response lacks required fields: {', '.join(missing)}"
            )
        ticker.index = pd.to_datetime(ticker.index, errors="coerce", utc=True)
        if ticker.index.isna().any():
            raise MarketDataError(f"{symbol}: provider returned invalid dates.")
        raw_bars = pd.DataFrame(index=ticker.index)
        for column in ("open", "high", "low", "close", "volume"):
            raw_bars[column] = pd.to_numeric(ticker[column], errors="coerce")
        raw_bars["symbol"] = symbol
        raw_bars.index.name = "date"
        bars.append(
            raw_bars.reset_index()[
                ["date", "symbol", "open", "high", "low", "close", "volume"]
            ]
        )

        dividends = ticker.get("dividends", pd.Series(0.0, index=ticker.index))
        splits = ticker.get("stock_splits", pd.Series(0.0, index=ticker.index))
        for date in ticker.index:
            dividend = float(dividends.loc[date]) if pd.notna(dividends.loc[date]) else 0.0
            split = float(splits.loc[date]) if pd.notna(splits.loc[date]) else 0.0
            if dividend or split:
                actions.append({
                    "date": date, "symbol": symbol,
                    "dividend": dividend, "stock_split": split,
                })

    if not bars:
        raise MarketDataError("Provider returned no market data.")
    combined = pd.concat(bars, ignore_index=True)
    if combined.empty:
        raise MarketDataError("Provider returned no market-data rows.")
    return combined, pd.DataFrame(actions, columns=["date", "symbol", "dividend", "stock_split"])


def normalize_adjusted_bars(
    downloaded: pd.DataFrame,
    symbols: Sequence[str],
) -> pd.DataFrame:
    """Create adjusted OHLCV for feature research, separate from raw fills."""
    adjusted_bars: list[pd.DataFrame] = []
    for symbol in symbols:
        ticker = _ticker_slice(downloaded, symbol)
        required = {"open", "high", "low", "close", "adj_close", "volume"}
        missing = sorted(required - set(ticker.columns))
        if missing:
            raise MarketDataError(
                f"{symbol}: adjusted history lacks fields: {', '.join(missing)}"
            )
        ticker.index = pd.to_datetime(ticker.index, errors="coerce", utc=True)
        ratio = pd.to_numeric(ticker["adj_close"], errors="coerce") / pd.to_numeric(
            ticker["close"], errors="coerce"
        )
        if ticker.index.isna().any() or ratio.isna().any() or (ratio <= 0).any():
            raise MarketDataError(f"{symbol}: invalid dates or adjustment factors.")
        adjusted = pd.DataFrame(index=ticker.index)
        for column in ("open", "high", "low", "close"):
            adjusted[column] = pd.to_numeric(ticker[column], errors="coerce") * ratio
        adjusted["volume"] = pd.to_numeric(ticker["volume"], errors="coerce")
        adjusted["symbol"] = symbol
        adjusted.index.name = "date"
        adjusted_bars.append(
            adjusted.reset_index()[
                ["date", "symbol", "open", "high", "low", "close", "volume"]
            ]
        )
    if not adjusted_bars:
        raise MarketDataError("Provider returned no adjusted market data.")
    return pd.concat(adjusted_bars, ignore_index=True)


def download_daily_bars(
    symbols: Sequence[str],
    start: str,
    end: str,
    output: str | Path,
    actions_output: str | Path,
    metadata_output: str | Path,
    downloader: Callable | None = None,
    adjusted_output: str | Path | None = None,
) -> dict:
    """Download raw daily bars, actions, and provenance; end date is exclusive."""
    normalized = sorted({symbol.strip().upper() for symbol in symbols if symbol.strip()})
    if not normalized:
        raise MarketDataError("Provide at least one nonblank ticker symbol.")
    start_date = pd.Timestamp(start)
    end_date = pd.Timestamp(end)
    if start_date >= end_date:
        raise MarketDataError("Start date must be earlier than end date.")
    if downloader is None:
        try:
            import yfinance as yf
        except ImportError as exc:
            raise MarketDataError(
                "yfinance is not installed. Run: python -m pip install -e \".[market-data]\""
            ) from exc
        downloader = yf.download

    try:
        raw = downloader(
            tickers=normalized, start=start, end=end, interval="1d",
            auto_adjust=False, actions=True, progress=False, threads=False,
            group_by="ticker",
        )
    except Exception as exc:
        raise MarketDataError(f"Market-data provider request failed: {exc}") from exc
    if raw is None or raw.empty:
        raise MarketDataError("Provider returned no rows for the requested symbols/date range.")

    bars, actions = normalize_history(raw, normalized)
    adjusted_bars = normalize_adjusted_bars(raw, normalized)
    # Reuse the canonical validator before writing any output.
    temp_path = Path(output).with_name(f".{Path(output).name}.validation.csv")
    temp_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        bars.to_csv(temp_path, index=False)
        validated, report = load_and_validate_csv(temp_path)
    finally:
        temp_path.unlink(missing_ok=True)

    output_path = Path(output)
    actions_path = Path(actions_output)
    metadata_path = Path(metadata_output)
    for path in (output_path, actions_path, metadata_path):
        path.parent.mkdir(parents=True, exist_ok=True)
    validated.to_csv(output_path, index=False, date_format="%Y-%m-%dT%H:%M:%S%z")
    if adjusted_output is not None:
        adjusted_path = Path(adjusted_output)
        adjusted_path.parent.mkdir(parents=True, exist_ok=True)
        adjusted_bars.to_csv(
            adjusted_path, index=False, date_format="%Y-%m-%dT%H:%M:%S%z"
        )
    actions.to_csv(actions_path, index=False, date_format="%Y-%m-%dT%H:%M:%S%z")
    metadata = {
        "provider": PROVIDER,
        "symbols_requested": normalized,
        "start_inclusive": start,
        "end_exclusive": end,
        "interval": "1d",
        "price_basis": "raw, unadjusted OHLC; corporate actions are a separate ledger",
        "adjusted_bars_file": str(adjusted_output) if adjusted_output else None,
        "volume_basis": "provider-reported volume; not independently adjusted",
        "corporate_actions_file": str(actions_path),
        "retrieved_at_utc": datetime.now(UTC).isoformat(),
        "rows": report.rows,
        "symbols_returned": report.symbols,
        "first_date": report.first_date,
        "last_date": report.last_date,
        "limitations": [
            "Unofficial Yahoo Finance interface; availability, schema, and rate limits may change.",
            "Not point-in-time data; historical values and corporate-action records "
            "may be revised.",
            "Raw OHLC is provider-reported and does not guarantee executable fills.",
            "No delisted-symbol universe, historical constituents, or "
            "survivorship-bias correction.",
            "Verify data rights and provider terms before any broader use.",
        ],
    }
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata
