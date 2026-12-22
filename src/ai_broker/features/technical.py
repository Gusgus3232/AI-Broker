"""Causal technical features for daily OHLCV bars."""
from __future__ import annotations

import numpy as np
import pandas as pd

REQUIRED_COLUMNS = ("date", "symbol", "open", "high", "low", "close", "volume")


def build_features(bars: pd.DataFrame) -> pd.DataFrame:
    """Add trailing indicators independently per symbol, using no future rows.

    Rolling indicators require a complete window. The current bar is included
    in same-day rolling volume and ATR calculations, so these features are
    intended for decisions made after that daily bar has closed.
    """
    missing = sorted(set(REQUIRED_COLUMNS) - set(bars.columns))
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(missing)}")
    if bars.empty:
        raise ValueError("Cannot build features from an empty DataFrame.")

    frame = bars.loc[:, REQUIRED_COLUMNS].copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce", utc=True)
    frame["symbol"] = frame["symbol"].astype("string").str.strip().str.upper()
    for column in ("open", "high", "low", "close", "volume"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    if frame.isna().any().any():
        raise ValueError("Input bars contain missing or non-numeric values.")
    if frame.duplicated(["symbol", "date"]).any():
        raise ValueError("Input contains duplicate symbol/date keys.")

    frame = frame.sort_values(["symbol", "date"], kind="stable").reset_index(drop=True)
    grouped = frame.groupby("symbol", sort=False, group_keys=False)
    close = grouped["close"]
    volume = grouped["volume"]

    frame["daily_return"] = close.pct_change(fill_method=None)
    for window in (5, 10, 20):
        frame[f"sma_{window}"] = close.transform(
            lambda values, window=window: values.rolling(window, min_periods=window).mean()
        )
        frame[f"momentum_{window}"] = close.transform(
            lambda values, window=window: values.div(values.shift(window)).sub(1)
        )

    frame["relative_volume_20"] = volume.transform(
        lambda values: values.div(values.rolling(20, min_periods=20).mean())
    )

    previous_close = grouped["close"].shift(1)
    true_range = pd.concat(
        [
            frame["high"] - frame["low"],
            (frame["high"] - previous_close).abs(),
            (frame["low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    frame["atr_14"] = true_range.groupby(frame["symbol"], sort=False).transform(
        lambda values: values.rolling(14, min_periods=14).mean()
    )
    frame["volatility_20"] = frame.groupby("symbol", sort=False)["daily_return"].transform(
        lambda values: values.rolling(20, min_periods=20).std() * np.sqrt(252)
    )
    return frame
