# Architecture

Data flow: market data -> validation -> features -> strategy -> independent risk engine -> paper execution -> monitoring.

- **data:** provider adapters, ingestion, normalization, validation, point-in-time storage.
- **features:** deterministic indicators and feature pipelines; no target leakage.
- **strategies:** baseline rules, candidate scoring, and later model-backed signals.
- **risk:** independent sizing, exposure limits, kill switches, pre-trade checks.
- **execution:** broker interface and paper-only adapter. No live execution in this milestone.
- **backtesting:** simulation with costs and chronological splits.
- **monitoring:** structured logs, trade journal, health checks, dashboard.

The strategy proposes an intent. The risk engine independently approves, sizes, or rejects it. Execution accepts only risk-approved intents. Model output cannot edit configuration. Initial scope is daily-bar swing research and paper trading; intraday, news automation, and ML ensembles are deferred.
