# UK/IRE Queue-Aware Execution Modelling Plan v16.12

## Modelling approach

This module adapts limit-order-book execution concepts to Betfair replay data.

Because the existing exports do not contain full ladder depth or true queue position, the simulator uses conservative proxies:

1. Visible touch size proxy
2. Spread penalty
3. Low-liquidity penalty
4. Replay-derived matched-volume velocity
5. Delay-window execution opportunity
6. Path MAE/MFE for adverse-selection pressure
7. Latency-adjusted slippage

## Research methods used

The design follows established microstructure principles:

- queue-reactive limit order book modelling
- fill probability estimation from queue state and order flow
- survival-style reasoning for fill likelihood
- adverse selection penalties when the path hits stop first
- separation of signal quality from execution quality

## Current limitations

This is not yet true Betfair queue reconstruction.

Missing from current data:

- exact price ladder depth at all levels
- amount ahead of us in the queue at the chosen price
- cancellations ahead of us
- order replacement behaviour
- real network latency measurements
- matched bet execution reports

## Next data upgrades

To improve this further, future scanner captures should persist:

- best 3 back/lay levels
- available size at each level
- traded volume deltas between scans
- timestamp precision
- candidate intended price
- simulated order age
- estimated queue ahead at entry and exit

## API compliance

This module performs no API calls.
It reads existing CSVs and writes research CSV/JSON outputs only.
