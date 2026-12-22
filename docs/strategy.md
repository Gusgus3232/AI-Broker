# Baseline momentum and relative-volume strategy

The first strategy is a deliberately simple, long-only research baseline. It is
not an AI model, has not been optimized, and has no demonstrated predictive
edge. Its purpose is to test the strategy/risk/backtest interfaces with
transparent rules.

## Entry rule

At the close of a daily bar, enter a long candidate only when all conditions
are true:

- Close is above the 20-session simple moving average.
- 5-session close-to-close momentum is positive.
- 20-session close-to-close momentum is positive.
- 20-session relative volume is at least 1.5.

## Exit rule

At the close of a daily bar while the simulated strategy state is long, exit
when either condition is true:

- Close is below the 10-session simple moving average; or
- 5-session momentum is zero or negative.

The strategy emits at most one entry while its reconstructed position state is
long. Each symbol has independent state. It does not size positions, account
for portfolio exposure, or approve trades; those are responsibilities of the
separate risk engine.

## Timing and limitations

Signals use only the current and prior daily bars. Because current-bar close,
volume, and derived features are known only after the bar closes, an emitted
entry/exit is marked for **no earlier than the next session's open**. The
strategy does not calculate that open, simulate fills, or model costs. Do not
fill at the same close that generated the signal.

The position state is reconstructed from the supplied feature file starting
at its first row. Supply sufficient preceding history and do not treat this
reconstructed state as a live account position. A real portfolio/risk layer
must reconcile actual holdings independently.

This baseline is not a recommendation to buy or sell any security. It is not
validated and must not be used for live trading. Evaluate only with
point-in-time-correct data, realistic spreads/slippage/fees, corporate-action
handling, chronological walk-forward splits, and benchmark comparisons.

## Run

```powershell
.\.venv\Scripts\python.exe -m ai_broker.cli generate-signals --input data/processed/features.csv --output data/processed/signals.csv
```
