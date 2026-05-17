# Betfair v19.1 Phase 1 - Replay Priority Scoring Layer

## Purpose
Adds a read-only replay-priority scoring layer for the Betfair Research Platform.

This phase does **not** change scanner cadence yet. It creates the scoring telemetry that Phase 2 can use for market-level routing.

## Safety
This phase:
- does not call the Betfair API
- does not place, cancel, replace, or manage orders
- does not alter paper trading
- does not alter scanner behaviour
- does not modify database schema
- writes CSV/JSON telemetry only under `Exports\ReplayPriority_v19_1\`

## Files added
```text
Engines/replay_priority_engine_v19_1.py
run_replay_priority_v19_1.py
Verify_Replay_Priority_v19_1_Phase1.py
Docs/README_REPLAY_PRIORITY_v19_1_PHASE1.md
```

## Run
From project root:

```powershell
python run_replay_priority_v19_1.py
```

## Verify
From project root:

```powershell
python Verify_Replay_Priority_v19_1_Phase1.py
```

## Outputs
```text
Exports\ReplayPriority_v19_1\replay_priority_scores_v19_1.csv
Exports\ReplayPriority_v19_1\replay_priority_market_summary_v19_1.csv
Exports\ReplayPriority_v19_1\replay_priority_report_v19_1.json
Exports\ReplayPriority_v19_1\replay_priority_generation_events_v19_1.csv
Logs\replay_priority_engine_v19_1.log
```

## Optional config block
No config change is required. If you want to tune thresholds later, add this optional section to `strategy_config.json`:

```json
"replay_priority_v19_1": {
  "recent_scan_limit": 8,
  "watchlist_threshold": 40.0,
  "hot_replay_threshold": 62.0,
  "execution_window_threshold": 78.0,
  "execution_window_min_minutes": 2.0,
  "execution_window_max_minutes": 12.0,
  "discovery_interval_seconds": 120,
  "watchlist_interval_seconds": 30,
  "hot_replay_interval_seconds": 8,
  "execution_window_interval_seconds": 2
}
```

## Rollback
Delete these files:

```text
Engines\replay_priority_engine_v19_1.py
run_replay_priority_v19_1.py
Verify_Replay_Priority_v19_1_Phase1.py
Docs\README_REPLAY_PRIORITY_v19_1_PHASE1.md
```

Optional cleanup:

```text
Exports\ReplayPriority_v19_1\
Logs\replay_priority_engine_v19_1.log
```

## Expected behavioural change
None in live scanner behaviour. This is intentional. Phase 1 generates replay-priority telemetry only.

## Phase 2 readiness
Phase 2 should consume `replay_priority_market_summary_v19_1.csv` to build per-market routing.
