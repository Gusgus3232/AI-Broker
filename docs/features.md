# Feature engineering

The `build-features` command calculates deterministic trailing indicators from
validated daily OHLCV bars:

- Daily close-to-close return.
- 5-, 10-, and 20-session simple moving averages and close-to-close momentum.
- 20-session relative volume (current bar volume divided by the trailing
  20-session average, including the current bar).
- 14-session average true range (ATR), using the current bar and prior close.
- 20-session annualized standard deviation of daily returns (√252 scaling).

All calculations are grouped by symbol and sorted chronologically. Rolling
statistics require a complete window and are left missing until enough history
exists. No future rows are used. Same-day volume and OHLC-derived values are
only available after that daily bar closes; do not treat them as pre-close
signals.

Example:

```powershell
.\.venv\Scripts\python.exe -m ai_broker.cli build-features --input data/processed/bars.csv --output data/processed/features.csv
```

This is feature generation, not a trading strategy or evidence of predictive
power. The sample dataset is too small to populate most rolling indicators.
Use substantially longer, point-in-time-correct, corporate-action-aware data
before research conclusions. Missing early-window values are expected.
