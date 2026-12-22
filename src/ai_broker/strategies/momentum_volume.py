"""Research-only long momentum/volume baseline strategy."""
from __future__ import annotations

import pandas as pd

REQUIRED_COLUMNS = (
    "date",
    "symbol",
    "close",
    "sma_10",
    "sma_20",
    "momentum_5",
    "momentum_20",
    "relative_volume_20",
)


def generate_signals(features: pd.DataFrame) -> pd.DataFrame:
    """Generate close-of-day entry/exit signals without using future rows.

    Entries require close > SMA20, positive 5- and 20-session momentum, and
    relative volume >= 1.5. Exits occur when close < SMA10 or 5-session
    momentum is non-positive. Signals are assumed actionable no earlier than
    the next session's open; this function does not simulate fills.
    """
    missing = sorted(set(REQUIRED_COLUMNS) - set(features.columns))
    if missing:
        raise ValueError(f"Missing required feature columns: {', '.join(missing)}")
    if features.empty:
        raise ValueError("Cannot generate signals from an empty DataFrame.")

    frame = features.copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce", utc=True)
    frame["symbol"] = frame["symbol"].astype("string").str.strip().str.upper()
    numeric_columns = (
        "close",
        "sma_10",
        "sma_20",
        "momentum_5",
        "momentum_20",
        "relative_volume_20",
    )
    for column in numeric_columns:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    if frame["date"].isna().any() or frame["symbol"].isna().any():
        raise ValueError("Signal input contains invalid dates or symbols.")
    if (frame["symbol"] == "").any():
        raise ValueError("Symbol values cannot be blank.")
    if frame.duplicated(["symbol", "date"]).any():
        raise ValueError("Signal input contains duplicate symbol/date keys.")

    frame = frame.sort_values(["symbol", "date"], kind="stable").reset_index(drop=True)
    actions: list[str] = []
    reasons: list[str] = []
    states: list[str] = []
    execution_timings: list[str] = []

    for _, group in frame.groupby("symbol", sort=False):
        in_position = False
        for row in group.itertuples(index=False):
            values_available = all(
                pd.notna(getattr(row, column))
                for column in numeric_columns
            )
            action = "HOLD"
            reason = "insufficient_features"
            timing = ""

            if values_available and in_position:
                if row.close < row.sma_10:
                    action = "EXIT_LONG"
                    reason = "close_below_sma_10"
                    timing = "next_session_open"
                    in_position = False
                elif row.momentum_5 <= 0:
                    action = "EXIT_LONG"
                    reason = "momentum_5_nonpositive"
                    timing = "next_session_open"
                    in_position = False
                else:
                    reason = "position_open_exit_conditions_not_met"
            elif values_available:
                entry_conditions = (
                    row.close > row.sma_20
                    and row.momentum_5 > 0
                    and row.momentum_20 > 0
                    and row.relative_volume_20 >= 1.5
                )
                if entry_conditions:
                    action = "ENTER_LONG"
                    reason = "trend_momentum_and_relative_volume_confirmed"
                    timing = "next_session_open"
                    in_position = True
                else:
                    reason = "entry_conditions_not_met"

            actions.append(action)
            reasons.append(reason)
            states.append("LONG" if in_position else "FLAT")
            execution_timings.append(timing)

    frame["signal_action"] = actions
    frame["signal_reason"] = reasons
    frame["position_state_after_signal"] = states
    frame["execution_timing"] = execution_timings
    return frame
