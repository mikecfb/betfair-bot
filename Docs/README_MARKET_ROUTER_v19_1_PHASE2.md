# Betfair v19.1 Phase 2 - Market Routing & Per-Market Cadence Allocation

## Purpose
Adds a deterministic, budget-governed market router between market discovery and market-book acquisition.

The existing scanner loop is preserved. Phase 2 changes **which discovered markets are eligible for market-book polling on each cycle**, based on Phase 1 replay-priority outputs and explicit telemetry-budget ceilings.

## Safety
This phase:
- does not call the Betfair API directly
- does not place, cancel, replace, or manage orders
- does not alter replay persistence tables
- does not alter paper-trade logic
- does not introduce streaming
- does not introduce multiprocessing or async rewrites
- writes routing telemetry only under `Exports\MarketRouter_v19_1\`

## Files added
```text
Engines/market_router_v19_1.py
run_market_router_v19_1.py
Verify_Market_Router_v19_1_Phase2.py
Docs/README_MARKET_ROUTER_v19_1_PHASE2.md
```

## Files replaced
```text
betfair_edge_bot.py
strategy_config.json
```

## What changes in `betfair_edge_bot.py`
The router is inserted after:
```python
markets = find_upcoming_markets(trading, cfg)
```

and before:
```python
list_market_books_chunked(...)
```

Instead of booking every discovered market every cycle, the scanner books `routed_markets` only.

If routing fails, the scanner falls back to the old behaviour and polls all discovered markets.

## Routing tiers
```text
DISCOVERY         sparse discovery polling
WATCHLIST         moderate cadence monitoring
HOT_REPLAY        dense replay-grade polling
EXECUTION_WINDOW  highest temporary telemetry density
```

## Budget protections
Configured in `strategy_config.json` under `market_router_v19_1`:
```text
global_market_book_budget_per_cycle
max_hot_replay_markets
max_execution_window_markets
min_discovery_markets_per_cycle
min_watchlist_markets_per_cycle
```

## Outputs
```text
Exports\MarketRouter_v19_1\market_router_status_v19_1.json
Exports\MarketRouter_v19_1\market_router_state_v19_1.json
Exports\MarketRouter_v19_1\market_router_decisions_v19_1.csv
Exports\MarketRouter_v19_1\market_router_events_v19_1.csv
```

## Verify
From project root:
```powershell
python Verify_Market_Router_v19_1_Phase2.py
```

## Run helper
After the scanner has run at least once:
```powershell
python run_market_router_v19_1.py
```

## Expected behaviour
- fewer low-value markets booked every cycle
- hot replay markets retain denser telemetry
- execution-window markets are capped and prioritised
- discovery markets are not starved
- routing decisions become visible and auditable

## Rollback
Restore the previous `betfair_edge_bot.py` and `strategy_config.json` from Git:
```powershell
git checkout -- betfair_edge_bot.py strategy_config.json
```

Then delete optional Phase 2 files:
```text
Engines\market_router_v19_1.py
run_market_router_v19_1.py
Verify_Market_Router_v19_1_Phase2.py
Docs\README_MARKET_ROUTER_v19_1_PHASE2.md
Exports\MarketRouter_v19_1\
```
