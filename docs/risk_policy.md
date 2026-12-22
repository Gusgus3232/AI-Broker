# Risk policy — provisional research defaults

These values are starting guardrails for research and paper testing, not optimized settings or guarantees. Test against gaps, slippage, liquidity, and correlated exposures.

- Planned risk per trade: 0.5% of paper equity
- Maximum position market value: 10% of paper equity
- Maximum open positions: 5
- Maximum aggregate planned stop risk: 2% of equity
- Daily loss shutdown threshold: 1%
- Weekly loss shutdown threshold: 2.5%
- Drawdown review threshold: 8%

Position value is not risk-at-stop. Stops can slip, gap, or fail to execute at the intended price; realized losses can exceed planned risk. The risk engine is independent of strategy output. Breached shutdown thresholds block new entries pending review. Log every decision.
