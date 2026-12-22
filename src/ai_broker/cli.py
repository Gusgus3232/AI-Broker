"""Command-line interface for research data workflows."""
from __future__ import annotations

import argparse
import sys

from ai_broker.data.csv_bars import MarketDataError, import_csv, load_and_validate_csv
from ai_broker.features.technical import build_features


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
    args = parser.parse_args()
    if args.command in (None, "status"):
        print("AI Broker research scaffold; market data CSV import is available.")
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
        from pathlib import Path

        destination = Path(args.output)
        destination.parent.mkdir(parents=True, exist_ok=True)
        features.to_csv(destination, index=False)
        print("Feature generation successful.")
        print(f"Rows: {len(features)}")
        print(f"Symbols: {features['symbol'].nunique()}")
        print(f"Features: {', '.join(features.columns[7:])}")
        print(f"Output: {args.output}")


if __name__ == "__main__":
    main()
