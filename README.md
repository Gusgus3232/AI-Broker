# AI Broker

An experimental, research-first trading system. The first milestone is a reproducible **daily-bar swing-trading paper-trading system**. Intraday trading and live brokerage execution are out of scope until separate validation gates are passed.

> **Safety:** This repository starts in research/paper mode. It must not submit live orders. No strategy is assumed profitable. Paper fills do not fully represent live execution.

## Planned system

1. Market data ingestion and validation
2. Point-in-time features and event/catalyst research
3. Strategy signals and candidate ranking
4. Independent portfolio/risk controls
5. Historical backtesting with realistic costs and walk-forward evaluation
6. Paper execution only
7. Monitoring, audit logs, and dashboard

See [architecture](docs/architecture.md), [roadmap](docs/roadmap.md), and [risk policy](docs/risk_policy.md).

## First working version

- Daily bars; swing horizon approximately 2–10 sessions
- Explicit universe and data-quality checks
- Simple baseline strategy before ML
- Chronological train/validation/test separation; no look-ahead leakage
- Fees, spread, slippage, gaps, and position sizing represented in tests
- Independent risk engine with hard limits
- Paper-only broker adapter
- Reproducible reports and monitoring dashboard

## Local setup (Windows 11 / PowerShell)

Use Python 3.11 or newer. Install Python and Git, clone this repository, then run:

```powershell
./scripts/bootstrap.ps1
./scripts/check.ps1
```

The bootstrap script creates a virtual environment and installs dependencies. It does not connect to a broker or place orders.

## Alpaca paper connection

The first Alpaca integration is read-only. Follow [the setup guide](docs/alpaca.md) to configure local paper credentials and run `alpaca-check`. It reads paper-account information and IEX quotes only; it cannot place orders.

## Development principles

- Paper trading first; no live execution in the MVP.
- The AI/model may propose trades but cannot modify risk limits.
- Every signal and simulated order must be explainable and logged.
- Use point-in-time data and strict chronological evaluation.
- Compare results with simple baselines and a benchmark.
- Keep secrets out of Git; `.env` is ignored.

## Status

This is an experimental research system, not a validated or profitable trading system. Historical backtests and paper results do not guarantee future performance.
