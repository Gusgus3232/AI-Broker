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

The CLI writes an equity curve and trade log plus summary metrics (return, maximum drawdown, trade count, win rate, annualized daily Sharpe, and a simple equal-weight mean-close benchmark). The benchmark is a rough reference, not a investable total-return benchmark.

This first version does not model dividends, splits, borrow, delisted securities, market impact, partial fills, taxes, cross-asset currency, survivorship bias, or point-in-time universe membership. Daily loss is measured from the prior session's closing equity to current session's open equity; weekly loss is measured from the prior week's final available close to the current open. These limits block new entries but do not automatically liquidate existing positions. Drawdown is measured from the running equity peak. Do not interpret the results as evidence of profitability. Validate data quality, corporate actions, universe selection, and walk-forward periods before drawing conclusions.

## Risk-limit validation

The backtest checks daily loss from the prior session close, weekly loss from the prior week's final close, and drawdown from the running equity peak before approving pending entries. A breached threshold blocks new entries; it does not automatically liquidate existing positions. End-of-test liquidation applies exit slippage and commission, records each remaining trade as `end_of_test`, and updates final equity and maximum drawdown to include liquidation costs.

Automated tests cover a daily gap-stop breach, accumulated weekly losses, a portfolio drawdown threshold, and final liquidation accounting. These are software-behavior checks, not evidence that the illustrative risk settings are optimal or that losses are capped: gaps, liquidity, and execution conditions can produce larger losses.
