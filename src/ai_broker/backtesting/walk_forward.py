"""Chronological walk-forward date splits for research validation."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class WalkForwardFold:
    fold: int
    train_start: pd.Timestamp
    train_end: pd.Timestamp
    test_start: pd.Timestamp
    test_end: pd.Timestamp


def make_walk_forward_splits(
    dates: pd.Series,
    train_sessions: int,
    test_sessions: int,
    step_sessions: int | None = None,
) -> list[WalkForwardFold]:
    """Create expanding chronological folds; test windows never overlap training."""
    if train_sessions < 2 or test_sessions < 1:
        raise ValueError("Training requires at least 2 sessions and testing at least 1.")
    step = test_sessions if step_sessions is None else step_sessions
    if step < 1:
        raise ValueError("step_sessions must be positive.")
    parsed = pd.to_datetime(dates, errors="coerce", utc=True).dropna()
    sessions = pd.DatetimeIndex(parsed.drop_duplicates().sort_values())
    if len(sessions) < train_sessions + test_sessions:
        raise ValueError("Not enough unique sessions for one train/test fold.")
    folds: list[WalkForwardFold] = []
    test_start_index = train_sessions
    while test_start_index + test_sessions <= len(sessions):
        train_start_index = 0
        test_end_index = test_start_index + test_sessions - 1
        folds.append(WalkForwardFold(
            fold=len(folds) + 1,
            train_start=sessions[train_start_index],
            train_end=sessions[test_start_index - 1],
            test_start=sessions[test_start_index],
            test_end=sessions[test_end_index],
        ))
        test_start_index += step
    return folds


def run_walk_forward(
    signals: pd.DataFrame,
    config,
    train_sessions: int,
    test_sessions: int,
    step_sessions: int | None = None,
) -> pd.DataFrame:
    """Backtest each untouched test window with prior rows retained as warm-up only."""
    from ai_broker.backtesting.engine import run_backtest

    if "date" not in signals:
        raise ValueError("Signals must contain a date column.")
    frame = signals.copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce", utc=True)
    if frame["date"].isna().any():
        raise ValueError("Signals contain invalid dates.")
    folds = make_walk_forward_splits(
        frame["date"], train_sessions, test_sessions, step_sessions
    )
    rows = []
    for fold in folds:
        # Keep pre-test rows for context, but suppress their actions so no
        # pre-test position can be carried into the out-of-sample interval.
        warmup = frame[frame["date"] < fold.test_start].copy()
        warmup["signal_action"] = "HOLD"
        test = frame[
            (frame["date"] >= fold.test_start) & (frame["date"] <= fold.test_end)
        ].copy()
        _, trades, metrics = run_backtest(pd.concat([warmup, test], ignore_index=True), config)
        rows.append({
            "fold": fold.fold,
            "train_start": fold.train_start,
            "train_end": fold.train_end,
            "test_start": fold.test_start,
            "test_end": fold.test_end,
            "initial_equity": metrics["initial_equity"],
            "final_equity": metrics["final_equity"],
            "total_return_pct": metrics["total_return_pct"],
            "max_drawdown_pct": metrics["max_drawdown_pct"],
            "trade_count": len(trades),
        })
    return pd.DataFrame(rows)
