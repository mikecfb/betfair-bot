# v16.13 Modelling Plan

This phase classifies execution-favourable, neutral, and hostile market states.

## Model philosophy

Signal discovery is treated as separate from execution state. A candidate can have a good signal but still be untradeable if spread, queue, slippage, exit probability, or adverse selection conditions are hostile.

## Research basis

The model follows a transparent queue-reactive-inspired approach:

- queue/fill probability depends on current state;
- order-flow intensity changes with queue and spread conditions;
- microstructure noise and volatility affect execution cost;
- adverse selection is treated as a penalty when the path moves against entry before usable exit.

## Deployment rule

No live or paper trading changes. Use this only to produce research outputs and dashboard read-only panels.
