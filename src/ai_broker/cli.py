"""Command-line interface for research data workflows."""
from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from ai_broker.backtesting.engine import BacktestConfig, run_backtest
from ai_broker.backtesting.holding_period import analyze_holding_periods
from ai_broker.data.alpaca_read_only import (
    AlpacaConnectionError,
    AlpacaReadOnlyClient,
    DEFAULT_SYMBOLS,
    validate_quote,
)
from ai_broker.data.csv_bars import MarketDataError, import_csv, load_and_validate_csv
from ai_broker.data.yahoo_history import download_daily_bars
from ai_broker.features.technical import build_features
from ai_broker.risk.engine import evaluate_entry
from ai_broker.strategies.momentum_volume import generate_signals


def exclude_symbols(
    signals: pd.DataFrame,
    execution_bars: pd.DataFrame | None,
    corporate_actions: pd.DataFrame | None,
    excluded_symbols: list[str],
) -> tuple[pd.DataFrame, pd.DataFrame | None, pd.DataFrame | None]:
    """Remove selected symbols consistently from a research backtest."""
    excluded = {symbol.strip().upper() for symbol in excluded_symbols}
    excluded.discard("")
    if not excluded:
        return signals, execution_bars, corporate_actions
    if "symbol" not in signals.columns:
        raise ValueError("Signal data must contain a symbol column.")
    available = set(signals["symbol"].astype(str).str.strip().str.upper())
    missing = sorted(excluded - available)
    if missing:
        raise ValueError(
            f"Excluded symbols not found in signal data: {', '.join(missing)}"
        )

    filtered_signals = signals.loc[
        ~signals["symbol"].astype(str).str.strip().str.upper().isin(excluded)
    ].copy()
    if filtered_signals.empty:
        raise ValueError("Excluding these symbols leaves no signal data.")

    filtered_execution = execution_bars
    if execution_bars is not None and "symbol" in execution_bars.columns:
        execution_symbols = (
            execution_bars["symbol"].astype(str).str.strip().str.upper()
        )
        filtered_execution = execution_bars.loc[
            ~execution_symbols.isin(excluded)
        ].copy()

    filtered_actions = corporate_actions
    if corporate_actions is not None and "symbol" in corporate_actions.columns:
        action_symbols = (
            corporate_actions["symbol"].astype(str).str.strip().str.upper()
        )
        filtered_actions = corporate_actions.loc[
            ~action_symbols.isin(excluded)
        ].copy()

    return filtered_signals, filtered_execution, filtered_actions


def main() -> None:
    parser = argparse.ArgumentParser(prog="ai-broker")
    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("status", help="Show current system safety status")
    subparsers.add_parser(
        "alpaca-check", help="Read Alpaca paper account and IEX quotes (read-only)"
    )
    watch_parser = subparsers.add_parser(
        "alpaca-watch", help="Poll and validate latest Alpaca IEX quotes (read-only)"
    )
    watch_parser.add_argument("--symbols", default=",".join(DEFAULT_SYMBOLS))
    watch_parser.add_argument("--interval-seconds", type=float, default=5.0)
    watch_parser.add_argument("--duration-seconds", type=float, default=60.0)
    watch_parser.add_argument("--max-quote-age-seconds", type=float, default=30.0)
    importer = subparsers.add_parser(
        "import-csv", help="Validate and normalize daily OHLCV CSV"
    )
    importer.add_argument("--input", required=True, help="Path to source CSV")
    importer.add_argument(
        "--output", default="data/processed/bars.csv", help="Normalized output path"
    )
    feature_parser = subparsers.add_parser(
        "build-features", help="Calculate causal daily-bar technical features"
    )
    feature_parser.add_argument("--input", required=True, help="Path to normalized bars CSV")
    feature_parser.add_argument(
        "--output", default="data/processed/features.csv", help="Feature output path"
    )
    signal_parser = subparsers.add_parser(
        "generate-signals", help="Generate research-only momentum/volume signals"
    )
    signal_parser.add_argument("--input", required=True, help="Path to feature CSV")
    signal_parser.add_argument(
        "--output", default="data/processed/signals.csv", help="Signal output path"
    )
    risk_parser = subparsers.add_parser(
        "evaluate-risk", help="Evaluate one hypothetical long entry (no order submitted)"
    )
    risk_parser.add_argument("--symbol", required=True)
    risk_parser.add_argument("--entry", required=True, type=float)
    risk_parser.add_argument("--stop", required=True, type=float)
    risk_parser.add_argument("--equity", required=True, type=float)
    risk_parser.add_argument("--daily-loss-pct", type=float, default=0.0)
    risk_parser.add_argument("--weekly-loss-pct", type=float, default=0.0)
    risk_parser.add_argument("--drawdown-pct", type=float, default=0.0)
    backtest_parser = subparsers.add_parser(
        "backtest", help="Run a chronological research-only portfolio backtest"
    )
    backtest_parser.add_argument("--input", required=True, help="Signal CSV with OHLCV and ATR")
    backtest_parser.add_argument("--actions", help="Optional raw-price corporate-actions CSV")
    backtest_parser.add_argument("--execution-bars", help="Raw OHLCV CSV for fills")
    backtest_parser.add_argument("--equity", type=float, default=100000.0)
    backtest_parser.add_argument("--slippage-bps", type=float, default=5.0)
    backtest_parser.add_argument("--commission-per-share", type=float, default=0.005)
    backtest_parser.add_argument(
        "--max-holding-sessions",
        type=int,
        help="Optional time exit after this many full sessions, filled at next open",
    )
    backtest_parser.add_argument("--equity-output", default="artifacts/equity_curve.csv")
    backtest_parser.add_argument("--trades-output", default="artifacts/trades.csv")
    backtest_parser.add_argument(
        "--exclude-symbol", action="append", default=[],
        help="Exclude a symbol from this run; repeat for multiple symbols",
    )
    holding_parser = subparsers.add_parser(
        "holding-period-analysis",
        help="Measure forward returns after entry signals",
    )
    holding_parser.add_argument("--input", required=True, help="Signal CSV")
    holding_parser.add_argument(
        "--detail-output", default="artifacts/holding_period_detail.csv"
    )
    holding_parser.add_argument(
        "--summary-output", default="artifacts/holding_period_summary.csv"
    )
    holding_parser.add_argument("--slippage-bps", type=float, default=5.0)
    holding_parser.add_argument("--commission-per-share", type=float, default=0.005)
    download_parser = subparsers.add_parser(
        "download-bars", help="Download raw daily bars and corporate-action metadata"
    )
    download_parser.add_argument("--symbols", required=True, help="Comma-separated ticker symbols")
    download_parser.add_argument("--start", required=True, help="Inclusive start date YYYY-MM-DD")
    download_parser.add_argument("--end", required=True, help="Exclusive end date YYYY-MM-DD")
    download_parser.add_argument("--output", default="data/raw/provider_bars.csv")
    download_parser.add_argument("--adjusted-output", default="data/processed/adjusted_bars.csv")
    download_parser.add_argument("--actions-output", default="data/raw/corporate_actions.csv")
    download_parser.add_argument("--metadata-output", default="data/raw/provider_metadata.json")
    args = parser.parse_args()
    if args.command in (None, "status"):
        print("AI Broker research pipeline: CSV import, features, and baseline signals.")
        print("Mode: research only; live trading disabled.")
        return
    if args.command == "alpaca-check":
        try:
            client = AlpacaReadOnlyClient.from_environment()
            snapshot = client.connection_snapshot()
        except AlpacaConnectionError as exc:
            print(f"Alpaca connection failed: {exc}", file=sys.stderr)
            raise SystemExit(2) from exc
        account = snapshot["account"]
        print("Alpaca paper connection successful (read-only; no orders submitted).")
        print(f"Account status: {account.get('status', 'unavailable')}")
        for field in ("currency", "cash", "buying_power", "equity", "portfolio_value"):
            if field in account:
                print(f"{field}: {account[field]}")
        print(f"Open positions: {len(snapshot['positions'])}")
        for position in snapshot["positions"]:
            print(
                f"  {position.get('symbol', '?')}: "
                f"qty={position.get('qty', '?')} "
                f"side={position.get('side', '?')} "
                f"market_value={position.get('market_value', '?')}"
            )
        print("Latest IEX quotes:")
        for symbol, quote in sorted(snapshot["quotes"].items()):
            print(
                f"  {symbol}: bid={quote.get('bp', 'n/a')} "
                f"ask={quote.get('ap', 'n/a')} "
                f"timestamp={quote.get('t', 'n/a')}"
            )
        print("Trading capability: disabled; this command performs GET requests only.")
        return
    if args.command == "alpaca-watch":
        if (
            args.interval_seconds <= 0
            or args.duration_seconds <= 0
            or args.max_quote_age_seconds <= 0
        ):
            parser.error("poll interval, duration, and maximum quote age must be positive")
        symbols = tuple(
            sorted({item.strip().upper() for item in args.symbols.split(",") if item.strip()})
        )
        if not symbols:
            parser.error("provide at least one symbol")
        try:
            client = AlpacaReadOnlyClient.from_environment()
            print("Polling Alpaca IEX quotes (read-only; no orders submitted).")
            print(
                f"Symbols: {', '.join(symbols)} | interval: {args.interval_seconds}s "
                f"| duration: {args.duration_seconds}s "
                f"| max age: {args.max_quote_age_seconds}s"
            )
            deadline = time.monotonic() + args.duration_seconds
            poll_number = 0
            while True:
                poll_number += 1
                now = datetime.now(timezone.utc)
                quotes = client.get_latest_quotes(symbols)
                print(f"Poll {poll_number} at {now.isoformat()}:")
                for symbol in symbols:
                    quote = quotes.get(symbol)
                    valid, reason = validate_quote(
                        quote,
                        max_age_seconds=args.max_quote_age_seconds,
                        now=now,
                    )
                    if valid:
                        print(
                            f"  {symbol}: VALID bid={float(quote['bp']):.4f} "
                            f"ask={float(quote['ap']):.4f} "
                            f"timestamp={quote['t']}"
                        )
                    else:
                        print(f"  {symbol}: REJECTED ({reason})")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                time.sleep(min(args.interval_seconds, remaining))
        except AlpacaConnectionError as exc:
            print(f"Alpaca quote polling failed: {exc}", file=sys.stderr)
            raise SystemExit(2) from exc
        print("Polling finished. Quote validation only; trading remains disabled.")
        return
    if args.command == "download-bars":
        try:
            metadata = download_daily_bars(
                args.symbols.split(","), args.start, args.end,
                args.output, args.actions_output, args.metadata_output,
                adjusted_output=args.adjusted_output,
            )
        except (MarketDataError, OSError, ValueError) as exc:
            print(f"Historical data download failed: {exc}", file=sys.stderr)
            raise SystemExit(2) from exc
        print("Historical data download successful.")
        print(f"Provider: {metadata['provider']}")
        print(f"Rows: {metadata['rows']}")
        print(f"Symbols: {metadata['symbols_returned']}")
        print(f"Date range: {metadata['first_date']} to {metadata['last_date']}")
        print(f"Raw OHLC bars: {args.output}")
        print(f"Adjusted research bars: {args.adjusted_output}")
        print(f"Corporate actions: {args.actions_output}")
        print(f"Provenance: {args.metadata_output}")
        print("Warning: provider data is not point-in-time and is not execution-grade.")
        return
    if args.command == "holding-period-analysis":
        try:
            signals = pd.read_csv(args.input)
            detail, summary = analyze_holding_periods(
                signals,
                slippage_bps_per_side=args.slippage_bps,
                commission_per_share=args.commission_per_share,
            )
        except (OSError, pd.errors.ParserError, ValueError) as exc:
            print(f"Holding-period analysis failed: {exc}", file=sys.stderr)
            raise SystemExit(2) from exc
        detail_path = Path(args.detail_output)
        summary_path = Path(args.summary_output)
        detail_path.parent.mkdir(parents=True, exist_ok=True)
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        detail.to_csv(detail_path, index=False)
        summary.to_csv(summary_path, index=False)
        print("Holding-period analysis complete (research only; no orders submitted).")
        print(summary.to_string(index=False) if not summary.empty else "No complete observations.")
        print(f"Detail: {detail_path}")
        print(f"Summary: {summary_path}")
        print("Forward returns are diagnostic, not portfolio simulation results.")
        return
    if args.command == "backtest":
        try:
            signal_frame = pd.read_csv(args.input)
            action_frame = pd.read_csv(args.actions) if args.actions else None
            execution_frame = (
                pd.read_csv(args.execution_bars) if args.execution_bars else None
            )
            signal_frame, execution_frame, action_frame = exclude_symbols(
                signal_frame, execution_frame, action_frame, args.exclude_symbol
            )
            equity_curve, trade_log, metrics = run_backtest(
                signal_frame,
                config=BacktestConfig(
                    initial_equity=args.equity,
                    slippage_bps=args.slippage_bps,
                    commission_per_share=args.commission_per_share,
                    max_holding_sessions=args.max_holding_sessions,
                ),
                corporate_actions=action_frame,
                execution_bars=execution_frame,
            )
        except (OSError, pd.errors.ParserError, ValueError) as exc:
            print(f"Backtest failed: {exc}", file=sys.stderr)
            raise SystemExit(2) from exc
        equity_path = Path(args.equity_output)
        trades_path = Path(args.trades_output)
        equity_path.parent.mkdir(parents=True, exist_ok=True)
        trades_path.parent.mkdir(parents=True, exist_ok=True)
        equity_curve.to_csv(equity_path, index=False)
        trade_log.to_csv(trades_path, index=False)
        print("Backtest complete (research only; no orders submitted).")
        if args.exclude_symbol:
            excluded = ", ".join(
                sorted({s.strip().upper() for s in args.exclude_symbol if s.strip()})
            )
            print(f"Excluded symbols: {excluded}")
        for key in ("initial_equity", "final_equity", "total_return_pct",
                    "max_drawdown_pct", "trade_count", "win_rate_pct",
                    "sharpe_daily_annualized", "benchmark_return_pct"):
            print(f"{key}: {metrics[key]}")
        print(f"Equity curve: {equity_path}")
        print(f"Trade log: {trades_path}")
        print("Metrics are experimental and not evidence of future performance.")
        return
    if args.command == "evaluate-risk":
        decision = evaluate_entry(
            symbol=args.symbol,
            entry_price=args.entry,
            stop_price=args.stop,
            equity=args.equity,
            daily_loss_pct=args.daily_loss_pct,
            weekly_loss_pct=args.weekly_loss_pct,
            drawdown_pct=args.drawdown_pct,
        )
        print("Risk evaluation complete (research only; no order submitted).")
        print(f"Approved: {decision.approved}")
        print(f"Symbol: {decision.symbol}")
        print(f"Quantity: {decision.quantity}")
        print(f"Estimated position value: {decision.estimated_position_value:.2f}")
        print(f"Estimated planned risk: {decision.estimated_planned_risk:.2f}")
        print(f"Reasons: {', '.join(decision.reasons)}")
        return
    if args.command == "import-csv":
        try:
            report = import_csv(args.input, args.output)
        except MarketDataError as exc:
            print(f"Data validation failed: {exc}", file=sys.stderr)
            raise SystemExit(2) from exc
        print("Market data import successful.")
        print(f"Rows: {report.rows}")
        print(f"Symbols: {report.symbols}")
        print(f"Date range: {report.first_date} to {report.last_date}")
        print(f"Output: {args.output}")
        return
    if args.command == "build-features":
        try:
            bars, _ = load_and_validate_csv(args.input)
            features = build_features(bars)
        except (MarketDataError, ValueError) as exc:
            print(f"Feature generation failed: {exc}", file=sys.stderr)
            raise SystemExit(2) from exc
        destination = Path(args.output)
        destination.parent.mkdir(parents=True, exist_ok=True)
        features.to_csv(destination, index=False)
        print("Feature generation successful.")
        print(f"Rows: {len(features)}")
        print(f"Symbols: {features['symbol'].nunique()}")
        print(f"Features: {', '.join(features.columns[7:])}")
        print(f"Output: {args.output}")
        return
    if args.command == "generate-signals":
        try:
            features = pd.read_csv(args.input)
            signals = generate_signals(features)
        except (OSError, pd.errors.ParserError, ValueError) as exc:
            print(f"Signal generation failed: {exc}", file=sys.stderr)
            raise SystemExit(2) from exc
        destination = Path(args.output)
        destination.parent.mkdir(parents=True, exist_ok=True)
        signals.to_csv(destination, index=False)
        counts = signals["signal_action"].value_counts()
        print("Signal generation successful (research only; no orders submitted).")
        print(f"Rows: {len(signals)}")
        print(f"Symbols: {signals['symbol'].nunique()}")
        for action in ("ENTER_LONG", "EXIT_LONG", "HOLD"):
            print(f"{action}: {int(counts.get(action, 0))}")
        print("Signal timing: next session open or later; fills are not simulated.")
        print(f"Output: {args.output}")


if __name__ == "__main__":
    main()
