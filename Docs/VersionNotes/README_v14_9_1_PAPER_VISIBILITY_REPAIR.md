# v14.9.1 Paper Visibility Repair

## Problem fixed

`Verify_v14_9.bat` failed inside:

`Engines\paper_trade_visibility_bridge_v14_9.py`

with:

`AttributeError: 'str' object has no attribute 'astype'`

The bridge expected a fallback strategy column to behave like a pandas Series. In some project states the fallback is a plain string, so `.astype(str)` fails.

## What this patch changes

It replaces the fragile one-line strategy fallback with safe logic:

1. use `strategy` column if present
2. otherwise use `simulated_strategy`
3. otherwise use `decision`
4. otherwise write `"SIMULATED"`

## Install

Extract this zip into:

`C:\Users\mikec\betfair-bot`

Then double-click:

`Apply_v14_9_1_Paper_Visibility_Repair.bat`

Then run:

`Verify_v14_9_1.bat`

## Safety

No live betting added.
No Betfair order placement added.
AUS paper trading remains disabled.
This only repairs the paper-visibility bridge.
