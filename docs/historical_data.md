# Historical data provider

## Initial adapter: Yahoo Finance through yfinance

This optional adapter downloads daily history without API credentials. It is an unofficial interface, not a guaranteed production data feed. Install with `python -m pip install -e ".[market-data]"`.

Example:

```powershell
.\.venv\Scripts\python.exe -m ai_broker.cli download-bars --symbols AAPL,MSFT,NVDA --start 2018-01-01 --end 2026-12-22
```

The end date is exclusive. The output includes raw, unadjusted OHLCV (`data/raw/provider_bars.csv`), adjusted research OHLCV (`data/processed/adjusted_bars.csv`), a separate corporate-actions CSV, and a JSON provenance sidecar. Build indicators and signals from adjusted research bars. For portfolio simulation, pass the raw file as `--execution-bars` and the action ledger as `--actions`; the engine converts signal-day ATR to the raw-price basis. Raw provider prices still do not guarantee executable historical fills. Volume is provider-reported.

## Asymmetric catalyst-driven research direction

The data layer is a prerequisite, not the strategy itself. The intended next research modules are:
- A broad, survivorship-aware historical universe rather than only today's winners.
- Catalyst/event records with publication timestamps, source URLs, event categories, and first-known timestamps.
- Price/volume reaction features measured only after information became public.
- Expected upside, downside-to-invalidation, gap risk, liquidity, and transaction-cost estimates.
- Candidate ranking by estimated payoff asymmetry and probability calibration, with hard risk-engine veto authority.
- Walk-forward evaluation by time and event type, including delisted names and negative/failed catalysts.

A high upside/downside ratio alone is not an edge. The strategy must estimate both outcome probabilities and payoff distributions, then demonstrate net-of-cost performance out of sample.

## Data limitations

Yahoo/yfinance history is not point-in-time. It can be revised, may have rate limits or gaps, and does not provide a complete historical tradable universe or delisted names. The adapter exports distinct raw and adjusted OHLCV files. Use adjusted bars for feature generation and raw bars plus the split/dividend ledger for backtests; do not apply the action ledger to adjusted execution prices. Verify licensing/terms. Do not use this dataset alone to claim a strategy is profitable or unbiased.
