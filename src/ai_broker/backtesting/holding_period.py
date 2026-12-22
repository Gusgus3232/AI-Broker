"""Forward-return diagnostics for short holding periods."""
from __future__ import annotations

import pandas as pd


def analyze_holding_periods(
    signals: pd.DataFrame,
    horizons: tuple[int, ...] = (1, 2, 3, 5, 10),
    slippage_bps_per_side: float = 5.0,
    commission_per_share: float = 0.005,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Measure forward returns after entry signals, not portfolio performance."""
    required = {"date", "symbol", "open", "close", "signal_action"}
    missing = sorted(required - set(signals.columns))
    if missing:
        raise ValueError(f"Signals missing columns: {', '.join(missing)}")
    if not horizons or any(
        not isinstance(value, int) or value <= 0 for value in horizons
    ):
        raise ValueError("Horizons must contain positive integers.")
    if not 0 <= slippage_bps_per_side < 10_000 or commission_per_share < 0:
        raise ValueError("Invalid transaction cost assumptions.")

    frame = signals.loc[:, ["date", "symbol", "open", "close", "signal_action"]].copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce", utc=True)
    frame["symbol"] = frame["symbol"].astype("string").str.strip().str.upper()
    for column in ("open", "close"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    if frame.isna().any().any() or (frame["symbol"] == "").any():
        raise ValueError("Signals contain invalid dates, symbols, or prices.")
    if (frame[["open", "close"]] <= 0).any().any():
        raise ValueError("Signal prices must be positive.")
    if frame.duplicated(["date", "symbol"]).any():
        raise ValueError("Signals contain duplicate date/symbol rows.")
    frame = frame.sort_values(["symbol", "date"], kind="stable")

    slip = slippage_bps_per_side / 10_000
    observations: list[dict] = []
    for symbol, group in frame.groupby("symbol", sort=True):
        rows = group.reset_index(drop=True)
        entry_indices = rows.index[rows["signal_action"].eq("ENTER_LONG")].tolist()
        for signal_index in entry_indices:
            entry_index = signal_index + 1
            if entry_index >= len(rows):
                continue
            entry = float(rows.loc[entry_index, "open"]) * (1 + slip)
            for horizon in sorted(set(horizons)):
                exit_index = entry_index + horizon - 1
                if exit_index >= len(rows):
                    continue
                exit_price = float(rows.loc[exit_index, "close"]) * (1 - slip)
                net_return = (
                    exit_price - entry - 2 * commission_per_share
                ) / entry * 100
                observations.append({
                    "symbol": symbol,
                    "signal_date": rows.loc[signal_index, "date"],
                    "entry_date": rows.loc[entry_index, "date"],
                    "exit_date": rows.loc[exit_index, "date"],
                    "holding_days": horizon,
                    "entry_price": entry,
                    "exit_price": exit_price,
                    "net_return_pct": net_return,
                })

    detail = pd.DataFrame(observations, columns=[
        "symbol", "signal_date", "entry_date", "exit_date", "holding_days",
        "entry_price", "exit_price", "net_return_pct",
    ])
    summary_rows = []
    for horizon, group in detail.groupby("holding_days", sort=True):
        summary_rows.append({
            "holding_days": int(horizon),
            "observations": len(group),
            "mean_net_return_pct": float(group["net_return_pct"].mean()),
            "median_net_return_pct": float(group["net_return_pct"].median()),
            "win_rate_pct": float(group["net_return_pct"].gt(0).mean() * 100),
        })
    summary = pd.DataFrame(summary_rows, columns=[
        "holding_days", "observations", "mean_net_return_pct",
        "median_net_return_pct", "win_rate_pct",
    ])
    return detail, summary
