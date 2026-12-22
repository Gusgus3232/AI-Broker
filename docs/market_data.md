# Market data CSV contract

Stage 1 begins with local CSV files. No vendor account, API key, network request, or broker connection is needed.

Required columns (case-insensitive): date, symbol, open, high, low, close, volume. One row represents one symbol and one daily bar. Prices must be positive; volume must be nonnegative; high/low must contain the open and close. Duplicate symbol/date keys are rejected. Symbols are normalized to uppercase and rows sorted by symbol/date. Dates are parsed as UTC timestamps.

Run from the repository root with the virtual environment active:

    python -m ai_broker.cli import-csv --input data/raw/sample_bars.csv --output data/processed/bars.csv

A successful import confirms only schema and basic OHLCV consistency. It does not establish data accuracy, completeness, corporate-action adjustment, exchange-calendar coverage, licensing, or point-in-time universe integrity. These must be addressed before strategy research or backtesting.


For automated historical downloads, see [historical data provider](historical_data.md). The downloader preserves provider provenance and corporate-action events separately.
