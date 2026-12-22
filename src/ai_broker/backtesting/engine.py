"""Chronological, research-only daily-bar portfolio backtest."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from ai_broker.risk.engine import OpenPosition, RiskConfig, evaluate_entry


@dataclass(frozen=True)
class BacktestConfig:
    initial_equity: float = 100_000.0
    slippage_bps: float = 5.0
    commission_per_share: float = 0.005
    stop_atr_multiple: float = 2.0
    max_holding_sessions: int | None = None
    risk: RiskConfig = RiskConfig()


def run_backtest(
    signals: pd.DataFrame,
    config: BacktestConfig = BacktestConfig(),
    benchmark: pd.DataFrame | None = None,
    corporate_actions: pd.DataFrame | None = None,
    execution_bars: pd.DataFrame | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Replay close-generated signals at the following session open.

    ATR known at signal close defines an initial long stop. Stops trigger on
    daily lows and fill at the worse of the open or stop, less slippage.
    Remaining positions are liquidated at the final close for reporting.

    Cash is enforced at each entry, including commissions. An optional
    benchmark must be a separate investable proxy series, such as SPY.
    Corporate actions are applied before ex-date open processing. Supply raw
    execution_bars when signals were built from adjusted research prices.
    """
    if signals.empty:
        raise ValueError("Cannot backtest an empty signal dataset.")
    required = {"date", "symbol", "open", "high", "low", "close", "atr_14", "signal_action"}
    missing = sorted(required - set(signals.columns))
    if missing:
        raise ValueError(f"Missing backtest columns: {', '.join(missing)}")
    frame = signals.copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce", utc=True)
    if frame["date"].isna().any():
        raise ValueError("Backtest contains invalid dates.")
    frame["symbol"] = frame["symbol"].astype("string").str.strip().str.upper()
    for col in ("open", "high", "low", "close", "atr_14"):
        frame[col] = pd.to_numeric(frame[col], errors="coerce")
    if frame[["open", "high", "low", "close"]].isna().any().any():
        raise ValueError("Backtest OHLC values must be present and numeric.")
    if (frame[["open", "high", "low", "close"]] <= 0).any().any():
        raise ValueError("Backtest OHLC prices must be positive.")
    if frame.duplicated(["date", "symbol"]).any():
        raise ValueError("Backtest contains duplicate date/symbol rows.")
    frame = frame.sort_values(["date", "symbol"], kind="stable")
    if execution_bars is not None:
        required_execution = {"date", "symbol", "open", "high", "low", "close"}
        missing_execution = sorted(required_execution - set(execution_bars.columns))
        if missing_execution:
            raise ValueError(
                f"Execution bars missing columns: {', '.join(missing_execution)}"
            )
        execution = execution_bars.loc[
            :, ["date", "symbol", "open", "high", "low", "close"]
        ].copy()
        execution["date"] = pd.to_datetime(
            execution["date"], errors="coerce", utc=True
        )
        execution["symbol"] = (
            execution["symbol"].astype("string").str.strip().str.upper()
        )
        for column in ("open", "high", "low", "close"):
            execution[column] = pd.to_numeric(execution[column], errors="coerce")
        if execution.isna().any().any() or (execution["symbol"] == "").any():
            raise ValueError("Execution bars contain invalid values.")
        if execution.duplicated(["date", "symbol"]).any():
            raise ValueError("Execution bars contain duplicate date/symbol rows.")
        execution = execution.rename(columns={
            column: f"raw_{column}"
            for column in ("open", "high", "low", "close")
        })
        frame = frame.merge(
            execution, on=["date", "symbol"], how="left", validate="one_to_one"
        )
        raw_columns = [
            f"raw_{column}" for column in ("open", "high", "low", "close")
        ]
        if frame[raw_columns].isna().any().any():
            raise ValueError("Execution bars do not cover every signal date/symbol.")
        adjusted_close = frame["close"].copy()
        if (adjusted_close <= 0).any() or (frame["raw_close"] <= 0).any():
            raise ValueError("Adjusted and raw closes must be positive.")
        atr_factor = frame["raw_close"] / adjusted_close
        frame["atr_14"] = frame["atr_14"] * atr_factor
        for column in ("open", "high", "low", "close"):
            frame[column] = frame[f"raw_{column}"]
        frame = frame.drop(columns=[
            f"raw_{column}" for column in ("open", "high", "low", "close")
        ])
    if not 0 <= config.slippage_bps < 10_000 or config.commission_per_share < 0:
        raise ValueError("Invalid transaction cost configuration.")
    if config.initial_equity <= 0 or config.stop_atr_multiple <= 0:
        raise ValueError("Initial equity and ATR multiple must be positive.")
    if config.max_holding_sessions is not None and config.max_holding_sessions < 1:
        raise ValueError("Maximum holding sessions must be at least one.")

    actions_by_date: dict[pd.Timestamp, list[dict]] = {}
    if corporate_actions is not None:
        required_actions = {"date", "symbol", "dividend", "stock_split"}
        missing_actions = sorted(required_actions - set(corporate_actions.columns))
        if missing_actions:
            raise ValueError(
                f"Corporate actions missing columns: {', '.join(missing_actions)}"
            )
        actions = corporate_actions.loc[
            :, ["date", "symbol", "dividend", "stock_split"]
        ].copy()
        actions["date"] = pd.to_datetime(actions["date"], errors="coerce", utc=True)
        actions["symbol"] = actions["symbol"].astype("string").str.strip().str.upper()
        actions["dividend"] = pd.to_numeric(actions["dividend"], errors="coerce")
        actions["stock_split"] = pd.to_numeric(actions["stock_split"], errors="coerce")
        if actions.isna().any().any() or (actions["symbol"] == "").any():
            raise ValueError("Corporate actions contain invalid values.")
        if (actions[["dividend", "stock_split"]] < 0).any().any():
            raise ValueError("Dividends and split ratios cannot be negative.")
        if actions.duplicated(["date", "symbol"]).any():
            raise ValueError("Corporate actions contain duplicate date/symbol rows.")
        for action in actions.itertuples(index=False):
            if action.stock_split not in (0, 1) and action.stock_split <= 0:
                raise ValueError("Stock split ratios must be positive.")
            actions_by_date.setdefault(action.date, []).append({
                "symbol": action.symbol,
                "dividend": float(action.dividend),
                "stock_split": float(action.stock_split),
            })

    slip = config.slippage_bps / 10_000
    cash = config.initial_equity
    positions: dict[str, dict] = {}
    pending: dict[str, tuple[str, float]] = {}
    trades: list[dict] = []
    equity_rows: list[dict] = []
    peak_equity = config.initial_equity
    week_start_equity = config.initial_equity
    prior_week = None
    prior_close_equity = config.initial_equity

    for date, day in frame.groupby("date", sort=True):
        week_key = (date.isocalendar().year, date.isocalendar().week)
        if prior_week != week_key:
            week_start_equity = prior_close_equity
            prior_week = week_key
        day_start_equity = prior_close_equity
        rows = {r.symbol: r for r in day.itertuples()}

        # Apply ex-date actions to positions held through the prior close.
        for action in actions_by_date.get(date, []):
            symbol = action["symbol"]
            if symbol not in positions:
                continue
            pos = positions[symbol]
            split_ratio = action["stock_split"]
            if split_ratio not in (0.0, 1.0):
                pos["qty"] *= split_ratio
                pos["entry"] /= split_ratio
                pos["stop"] /= split_ratio
                pos["last_close"] /= split_ratio
            if action["dividend"] > 0:
                cash += pos["qty"] * action["dividend"]

        # Existing protective stops are evaluated before scheduled signal exits.
        for symbol in list(positions):
            if symbol not in rows:
                continue
            row = rows[symbol]
            pos = positions[symbol]
            if row.low <= pos["stop"]:
                raw_exit = min(row.open, pos["stop"])
                fill = raw_exit * (1 - slip)
                fee = pos["qty"] * config.commission_per_share
                cash += pos["qty"] * fill - fee
                pnl = (fill - pos["entry"]) * pos["qty"] - pos["entry_fee"] - fee
                trades.append({"symbol": symbol, "entry_date": pos["entry_date"], "exit_date": date,
                               "quantity": pos["qty"], "entry_price": pos["entry"],
                               "exit_price": fill, "pnl": pnl, "exit_reason": "atr_stop"})
                del positions[symbol]
                pending.pop(symbol, None)

        # Time exits occur at the open after the configured number of full sessions.
        if config.max_holding_sessions is not None:
            for symbol in list(positions):
                if symbol not in rows:
                    continue
                pos = positions[symbol]
                pos["sessions_held"] += 1
                if pos["sessions_held"] < config.max_holding_sessions:
                    continue
                row = rows[symbol]
                fill = row.open * (1 - slip)
                fee = pos["qty"] * config.commission_per_share
                cash += pos["qty"] * fill - fee
                pnl = (fill - pos["entry"]) * pos["qty"] - pos["entry_fee"] - fee
                trades.append({
                    "symbol": symbol,
                    "entry_date": pos["entry_date"],
                    "exit_date": date,
                    "quantity": pos["qty"],
                    "entry_price": pos["entry"],
                    "exit_price": fill,
                    "pnl": pnl,
                    "exit_reason": "time_exit",
                })
                del positions[symbol]
                pending.pop(symbol, None)

        # Pending exits from the prior close fill at today's open.
        for symbol, (action, _) in list(pending.items()):
            if action == "EXIT_LONG" and symbol in positions and symbol in rows:
                row = rows[symbol]
                pos = positions.pop(symbol)
                fill = row.open * (1 - slip)
                fee = pos["qty"] * config.commission_per_share
                cash += pos["qty"] * fill - fee
                pnl = (fill - pos["entry"]) * pos["qty"] - pos["entry_fee"] - fee
                trades.append({"symbol": symbol, "entry_date": pos["entry_date"], "exit_date": date,
                               "quantity": pos["qty"], "entry_price": pos["entry"],
                               "exit_price": fill, "pnl": pnl, "exit_reason": "signal_exit"})
                pending.pop(symbol, None)

        # Measure loss limits against the prior close, using today's executable opens.
        open_equity = cash + sum(
            p["qty"] * rows[s].open if s in rows else p["qty"] * p["last_close"]
            for s, p in positions.items()
        )
        daily_loss = max(0.0, (day_start_equity - open_equity) / day_start_equity)
        weekly_loss = max(0.0, (week_start_equity - open_equity) / week_start_equity)
        drawdown = max(0.0, (peak_equity - open_equity) / peak_equity)

        # Pending entries from the prior close are risk checked at today's open.
        for symbol, (action, atr) in list(pending.items()):
            if action != "ENTER_LONG" or symbol not in rows or symbol in positions:
                continue
            row = rows[symbol]
            entry = row.open * (1 + slip)
            stop = entry - config.stop_atr_multiple * atr
            if pd.isna(atr) or atr <= 0 or stop <= 0:
                pending.pop(symbol, None)
                continue
            equity_now = cash + sum(
                p["qty"] * rows[s].open if s in rows else p["qty"] * p["last_close"]
                for s, p in positions.items()
            )
            open_risk = tuple(
                OpenPosition(s, p["qty"], p["entry"], p["stop"])
                for s, p in positions.items()
            )
            decision = evaluate_entry(
                symbol=symbol, entry_price=entry, stop_price=stop, equity=equity_now,
                positions=open_risk, daily_loss_pct=daily_loss, weekly_loss_pct=weekly_loss,
                drawdown_pct=drawdown, config=config.risk,
            )
            if decision.approved and decision.quantity > 0:
                # Cash is a hard portfolio constraint, including entry commission.
                affordable_qty = int(cash // (entry + config.commission_per_share))
                qty = min(decision.quantity, affordable_qty)
                fee = qty * config.commission_per_share
                if qty <= 0:
                    pending.pop(symbol, None)
                    continue
                cash -= qty * entry + fee
                positions[symbol] = {
                    "qty": qty,
                    "entry": entry,
                    "stop": stop,
                    "entry_date": date,
                    "entry_fee": fee,
                    "last_close": row.close,
                    "sessions_held": 0,
                }
            pending.pop(symbol, None)

        # Record signals at today's close for execution no earlier than next session.
        for row in day.itertuples():
            if row.signal_action in ("ENTER_LONG", "EXIT_LONG"):
                pending[row.symbol] = (row.signal_action, row.atr_14)

        for symbol, pos in positions.items():
            if symbol in rows:
                pos["last_close"] = rows[symbol].close
        equity = cash + sum(p["qty"] * p["last_close"] for p in positions.values())
        peak_equity = max(peak_equity, equity)
        prior_close_equity = equity
        equity_rows.append({"date": date, "equity": equity, "cash": cash,
                            "open_positions": len(positions),
                            "drawdown_pct": (peak_equity - equity) / peak_equity})

    # Mark remaining positions to the last available close; explicitly classify these exits.
    if equity_rows:
        last_date = frame["date"].max()
        last_rows = frame[frame["date"] == last_date].set_index("symbol")
        for symbol, pos in list(positions.items()):
            if symbol not in last_rows.index:
                continue
            fill = float(last_rows.loc[symbol, "close"]) * (1 - slip)
            fee = pos["qty"] * config.commission_per_share
            cash += pos["qty"] * fill - fee
            pnl = (fill - pos["entry"]) * pos["qty"] - pos["entry_fee"] - fee
            trades.append({
                "symbol": symbol,
                "entry_date": pos["entry_date"],
                "exit_date": last_date,
                "quantity": pos["qty"],
                "entry_price": pos["entry"],
                "exit_price": fill,
                "pnl": pnl,
                "exit_reason": "end_of_test",
            })
        positions.clear()
        equity_rows[-1]["equity"] = cash
        equity_rows[-1]["cash"] = cash
        equity_rows[-1]["open_positions"] = 0
        peak_equity = max(peak_equity, cash)
        equity_rows[-1]["drawdown_pct"] = (peak_equity - cash) / peak_equity

    equity_curve = pd.DataFrame(equity_rows)
    trade_log = pd.DataFrame(trades, columns=[
        "symbol", "entry_date", "exit_date", "quantity", "entry_price",
        "exit_price", "pnl", "exit_reason",
    ])
    final_equity = float(equity_curve["equity"].iloc[-1])
    total_return = final_equity / config.initial_equity - 1
    max_drawdown = float(equity_curve["drawdown_pct"].max())
    daily_returns = equity_curve["equity"].pct_change().dropna()
    sharpe = (
        float((daily_returns.mean() / daily_returns.std()) * (252 ** 0.5))
        if len(daily_returns) > 1 and daily_returns.std() > 0
        else 0.0
    )
    benchmark_return = None
    if benchmark is not None:
        required_benchmark = {"date", "close"}
        missing_benchmark = sorted(required_benchmark - set(benchmark.columns))
        if missing_benchmark:
            raise ValueError(f"Benchmark missing columns: {', '.join(missing_benchmark)}")
        benchmark_frame = benchmark.copy()
        benchmark_frame["date"] = pd.to_datetime(benchmark_frame["date"], errors="coerce", utc=True)
        benchmark_frame["close"] = pd.to_numeric(benchmark_frame["close"], errors="coerce")
        benchmark_frame = benchmark_frame.dropna(subset=["date", "close"]).sort_values("date")
        benchmark_frame = benchmark_frame[
            (benchmark_frame["date"] >= equity_curve["date"].min())
            & (benchmark_frame["date"] <= equity_curve["date"].max())
        ]
        if benchmark_frame.empty or (benchmark_frame["close"] <= 0).any():
            raise ValueError("Benchmark must contain positive closes within the backtest dates.")
        benchmark_return = (float(benchmark_frame["close"].iloc[-1]) /
                            float(benchmark_frame["close"].iloc[0]) - 1) * 100
    metrics = {
        "initial_equity": config.initial_equity, "final_equity": final_equity,
        "total_return_pct": total_return * 100, "max_drawdown_pct": max_drawdown * 100,
        "trade_count": len(trade_log),
        "win_rate_pct": (
            float((trade_log["pnl"] > 0).mean() * 100) if len(trade_log) else 0.0
        ),
        "sharpe_daily_annualized": sharpe,
        "benchmark_return_pct": benchmark_return,
        "cost_model": {"slippage_bps_per_side": config.slippage_bps,
                       "commission_per_share": config.commission_per_share},
        "research_only": True,
    }
    return equity_curve, trade_log, metrics
