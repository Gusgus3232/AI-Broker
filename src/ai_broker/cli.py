"""Command-line interface for research data workflows."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from ai_broker.data.csv_bars import MarketDataError, import_csv, load_and_validate_csv
from ai_broker.features.technical import build_features
from ai_broker.strategies.momentum_volume import generate_signals


def main() -> None:
    parser = argparse.ArgumentParser(prog="ai-broker")
    subparsers = parser.add_subparsers(dest="command")
    subparsers.add_parser("status", help="Show current system safety status")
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
    args = parser.parse_args()
    if args.command in (None, "status"):
        print("AI Broker research pipeline: CSV import, features, and baseline signals.")
        print("Mode: research only; live trading disabled.")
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
