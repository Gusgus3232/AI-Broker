# Roadmap to first working version

## Stage 0 — Environment
- [x] Establish project layout and safety defaults
- [ ] Install Python/Git and create local virtual environment
- [ ] Verify tests and lint locally

## Stage 1 — Data foundation
- [ ] Choose provider and document coverage/licensing
- [ ] Download a small daily-bar sample
- [ ] Validate timestamps, missing bars, duplicates, splits, adjusted-price semantics
- [ ] Save reproducible datasets with metadata

## Stage 2 — Research baseline
- [ ] Implement tested indicators/features
- [ ] Define a simple non-ML baseline strategy
- [ ] Define point-in-time universe and benchmark
- [ ] Add chronological train/validation/test and leakage checks

## Stage 3 — Backtest and risk
- [ ] Model spread, slippage, fees, and gaps
- [ ] Implement portfolio sizing and independent risk checks
- [ ] Test loss stops, exposure caps, and drawdown alerts
- [ ] Produce performance and trade-level reports

## Stage 4 — Paper system
- [ ] Add paper broker adapter and local-only credentials
- [ ] Add order reconciliation, idempotency, and audit journal
- [ ] Run paper sessions with alerts
- [ ] Compare paper fills with backtest assumptions

## Stage 5 — MVP dashboard
- [ ] Display equity, positions, signals, rejected trades, and risk status
- [ ] Show trade rationale and data freshness
- [ ] Add operational health and error reporting

## Deferred
Intraday trading, news-driven automation, complex ML ensembles, and all live trading. Each requires separate validation; live trading is not implemented here.
