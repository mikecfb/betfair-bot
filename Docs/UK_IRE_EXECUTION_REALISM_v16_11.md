# UK/IRE Execution Realism v16.11 - Modelling Plan

## Research direction

The execution model follows a conservative market-microstructure approach:

1. Treat the exchange as a limit-order-book style market.
2. Separate signal quality from execution quality.
3. Model entry fill, partial fill, exit fill and slippage explicitly.
4. Report optimistic/base/conservative ranges rather than pretending to know true queue position from incomplete CSVs.
5. Use the result as a research gate, not a trading trigger.

## Components built

- Canonical delayed-entry replay adapter
- Queue/fill probability estimator
- Partial-fill estimator
- Exit fill probability estimator
- Slippage model
- Commission-adjusted tick expectancy
- Sensitivity reports
- API compliance scanner

## Compliance

This module:

- does not import Betfair API clients
- does not call `placeOrders`, `cancelOrders`, `replaceOrders` or `updateOrders`
- does not modify the database
- does not alter scanner settings
- does not place live or paper trades

## Next development step

The next serious upgrade should log real paper-order lifecycle events so the execution model can be calibrated against observed fill rates rather than scenario assumptions.
