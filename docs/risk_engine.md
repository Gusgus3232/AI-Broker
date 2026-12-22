# Independent risk engine

The risk engine is separate from strategy signals and only evaluates hypothetical long entries. It does not create orders, simulate fills, or connect to a broker.

## Position sizing

Shares are floored to the smaller of the per-trade stop-risk budget and maximum position-value cap. A further aggregate planned stop-risk cap is applied across supplied open positions.

## Entry gates

Entries are rejected for invalid prices/stops, duplicate symbols, a full position count, daily or weekly loss shutdowns, drawdown review threshold, or aggregate planned risk breaches. Decisions include machine-readable reason codes.

## Important limitations

- Percentages are fractions (0.01 = 1%).
- Caller must provide accurate current equity, open positions, and loss/drawdown measurements.
- Open-position planned risk assumes the stop is honored; gaps, slippage, liquidity, and stop failures can produce larger losses.
- This initial engine handles long positions only and does not model fees, borrow, partial fills, portfolio correlation, sector concentration, or overnight gaps.
- The configured limits are provisional research defaults, not optimized settings or guaranteed loss limits.
- Approval is not an instruction to trade. Research-only mode remains enforced.
