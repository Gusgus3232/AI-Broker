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


def generate_signals(
    features: pd.DataFrame,
    execution_feedback: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Generate close-of-day entry/exit signals without using future rows.

    Entries require close > SMA20, positive 5- and 20-session momentum, and
    relative volume >= 1.5. Exits occur when close < SMA10 or 5-session
    momentum is non-positive. Signals are assumed actionable no earlier than
    the next session's open; this function does not simulate fills. Optional
    execution feedback reconciles actual position state before each day's signal.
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
    feedback_by_key: dict[tuple[str, pd.Timestamp], bool] = {}
    if execution_feedback is not None:
        feedback_required = {"date", "symbol", "in_position"}
        missing_feedback = sorted(feedback_required - set(execution_feedback.columns))
        if missing_feedback:
            raise ValueError(f"Execution feedback missing columns: {missing_feedback}")
        feedback = execution_feedback.loc[:, ["date", "symbol", "in_position"]].copy()
        feedback["date"] = pd.to_datetime(feedback["date"], errors="coerce", utc=True)
        feedback["symbol"] = feedback["symbol"].astype("string").str.strip().str.upper()
        if feedback["date"].isna().any() or feedback["symbol"].isna().any():
            raise ValueError("Execution feedback contains invalid dates or symbols.")
        if (feedback["symbol"] == "").any():
            raise ValueError("Execution feedback symbols cannot be blank.")
        valid_states = feedback["in_position"].isin([True, False, 0, 1])
        if feedback["in_position"].isna().any() or not valid_states.all():
            raise ValueError("Execution feedback in_position values must be boolean.")
        if feedback.duplicated(["symbol", "date"]).any():
            raise ValueError("Execution feedback contains duplicate symbol/date keys.")
        feedback_by_key = {
            (row.symbol, row.date): bool(row.in_position)
            for row in feedback.itertuples(index=False)
        }

    actions: list[str] = []
    reasons: list[str] = []
    states: list[str] = []
    execution_timings: list[str] = []

    for _, group in frame.groupby("symbol", sort=False):
        in_position = False
        for row in group.itertuples(index=False):
            feedback_key = (row.symbol, row.date)
            if feedback_key in feedback_by_key:
                in_position = feedback_by_key[feedback_key]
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
