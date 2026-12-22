# Portfolio backtesting (research only)

Run the simulator on daily signal rows. Signals created from a close are eligible for execution at the next available session open, never on the same close.

## Execution assumptions

- Market entries and signal exits fill at the next session open with configurable adverse slippage.
- Commission is charged per share on both sides.
- Initial protective stop is entry minus a configurable ATR multiple, using ATR available at the signal close.
- Daily low triggers the stop; a gap below the stop fills from the worse opening price, then applies adverse slippage.
- Open positions are marked to close. Remaining positions are liquidated at the final close and labeled `end_of_test`.
- Entry sizing is passed through the independent risk engine.

## Outputs and limitations

The CLI writes an equity curve and trade log plus summary metrics. The Python API accepts a separate benchmark DataFrame with `date` and `close` columns; use an investable proxy such as SPY with a consistent adjusted-total-return series. Without that argument, `benchmark_return_pct` is null rather than presenting an arbitrary average of unrelated stock prices as a benchmark. The CLI does not yet expose a benchmark-file argument.

Available cash is enforced at entry, including entry commissions; risk-approved quantity is reduced to the affordable whole-share quantity, and entries with no affordable shares are skipped. Optional corporate-action rows (`date`, `symbol`, `dividend`, `stock_split`) are applied before ex-date open processing. Splits adjust held share quantity and per-share entry/stop basis; cash dividends are credited for shares held through the prior close. Build signals from adjusted research bars, then supply matching raw OHLCV through `execution_bars` (CLI `--execution-bars`) and the action ledger through `corporate_actions` (CLI `--actions`). The engine converts signal-day ATR to the raw-price basis and uses raw OHLC for fills and stops. Never apply the action ledger to already adjusted execution prices. The simulator still does not model borrow, delisted securities, market impact, partial fills, taxes, cross-asset currency, survivorship bias, or point-in-time universe membership. The strategy generator remains a signal-intent generator and does not simulate fills. It now accepts optional execution feedback (`date`, `symbol`, `in_position`) to reconcile actual position state before generating each date's signal. Supply a row for each symbol/date where broker or simulator state is authoritative; for example, `in_position=False` after a rejected entry allows the strategy to issue a fresh entry signal when conditions still hold. Without feedback, the generator retains its original internal signal-state behavior. The backtest independently tracks actual filled positions. Daily loss is measured from the prior session's closing equity to current session's open equity; weekly loss is measured from the prior week's final available close to the current open. These limits block new entries but do not automatically liquidate existing positions. Drawdown is measured from the running equity peak. Do not interpret the results as evidence of profitability. Validate data quality, corporate actions, universe selection, and walk-forward periods before drawing conclusions.

## Risk-limit validation

The backtest checks daily loss from the prior session close, weekly loss from the prior week's final close, and drawdown from the running equity peak before approving pending entries. A breached threshold blocks new entries; it does not automatically liquidate existing positions. End-of-test liquidation applies exit slippage and commission, records each remaining trade as `end_of_test`, and updates final equity and maximum drawdown to include liquidation costs.

Automated tests cover a daily gap-stop breach, accumulated weekly losses, a portfolio drawdown threshold, and final liquidation accounting. These are software-behavior checks, not evidence that the illustrative risk settings are optimal or that losses are capped: gaps, liquidity, and execution conditions can produce larger losses.


## Walk-forward validation

The `ai_broker.backtesting.walk_forward` module provides expanding chronological folds:

```python
from ai_broker.backtesting.engine import BacktestConfig
from ai_broker.backtesting.walk_forward import run_walk_forward

folds = run_walk_forward(signals, BacktestConfig(), train_sessions=252, test_sessions=63)
```

Earlier rows are retained only as warm-up context with trading actions suppressed; trades are permitted only in each out-of-sample test window. These folds validate a fixed strategy; they do not train or tune a model. Parameter selection must occur only inside each training window and be frozen before its test window.

The Yahoo adapter exports adjusted research bars separately from raw execution bars and the action ledger. Pass raw bars through `execution_bars` and actions through `corporate_actions`, or use CLI `--execution-bars` and `--actions`. Splits and dividends are applied only to positions held before the ex-date open. This remains a simplified daily-bar accounting model: provider action data can be revised, taxes and withholding are omitted, and execution prices remain estimates.


## Symbol concentration sensitivity

Use `backtest --exclude-symbol` to rerun the same portfolio simulation after removing one or more symbols from the signal universe. The CLI removes those symbols consistently from signals, raw execution bars, and corporate actions. This is a diagnostic sensitivity check, not a replacement for testing on a broader point-in-time universe.

For example, to test whether the historical result depends heavily on NVDA, preserve the original outputs and write the exclusion run to separate files:

```powershell
.\.venv\Scripts\python.exe -m ai_broker.cli backtest --input data/processed/signals.csv --execution-bars data/raw/provider_bars.csv --actions data/raw/corporate_actions.csv --exclude-symbol NVDA --equity-output artifacts/equity_curve_without_nvda.csv --trades-output artifacts/trades_without_nvda.csv
```

Compare final equity, total return, maximum drawdown, trade count, win rate, and Sharpe with the full-universe run. The same initial equity, cost assumptions, risk limits, and dates are retained. Excluding a symbol also changes portfolio competition for cash and risk capacity, so the resulting trades in the remaining symbols may differ from the original run.


## Short holding-period diagnostics

Run `holding-period-analysis` to measure forward returns for 1, 2, 3, 5, and 10 trading sessions after each `ENTER_LONG` signal. Entry is the next available session open; exit is the close after the requested number of sessions. The report includes per-signal observations and a horizon summary, with configurable per-side slippage and per-share commissions.

This is an event-level diagnostic, not a portfolio backtest: observations can overlap, it does not apply the portfolio risk engine, stops, cash constraints, or corporate-action cash accounting, and incomplete forward windows are omitted. It uses the supplied signal OHLC price basis. Use adjusted research prices for this diagnostic and interpret the results as exploratory evidence only.


## Portfolio time-based exits

The portfolio backtester accepts an optional `max_holding_sessions` setting (CLI: `--max-holding-sessions`). A position is exited at the next available session open after the configured number of full sessions have elapsed since entry. For example, a one-session limit entered at Monday's open exits at Tuesday's open, unless an ATR stop exits first. ATR stops take precedence over time exits; time exits take precedence over pending signal exits. The setting is disabled by default so existing backtests retain their prior behavior.

Run separate portfolio simulations for each candidate horizon, using the same data, risk settings, and costs but distinct output files. Compare returns, drawdown, trade count, and exit reasons. These historical simulations remain exploratory and do not establish future performance.
