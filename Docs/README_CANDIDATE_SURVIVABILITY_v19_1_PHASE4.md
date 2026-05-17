# Betfair v19.1 Phase 4: Candidate Survivability & Progressive Confidence

Research-only shadow layer for retaining behavioural telemetry before the binary candidate filters reject runners.

## What it does
- Reads existing `price_snapshots` from the local SQLite database.
- Reads router/elasticity exports when available.
- Scores runners into progressive states:
  - `OBSERVED_NOISE`
  - `OBSERVED_PRESSURE`
  - `EMERGING`
  - `VIABLE_WATCH`
  - `EXECUTION_READY_SHADOW`
  - `QUALITY_BLOCKED`
- Exports filter pressure analysis.
- Leaves paper-trade gates unchanged.

## What it does NOT do
- Does not call Betfair API.
- Does not place orders.
- Does not open paper trades.
- Does not modify database schema.
- Does not loosen live or paper-trade execution gates.

## Outputs
Generated under:

```text
Exports\CandidateSurvivability_v19_1\
```

Files:

```text
candidate_survivability_status_v19_1.json
candidate_survivability_states_v19_1.csv
candidate_filter_analysis_v19_1.json
candidate_survivability_events_v19_1.csv
```

## Verify

```powershell
python Verify_Candidate_Survivability_v19_1_Phase4.py
```

## Run manually

```powershell
python run_candidate_survivability_v19_1.py
```

## Scanner integration
`betfair_edge_bot.py` calls Phase 4 after regional collection and hotlist telemetry, then prints a short survivability summary.

## Rollback
Delete:

```text
Engines\candidate_survivability_v19_1.py
Verify_Candidate_Survivability_v19_1_Phase4.py
run_candidate_survivability_v19_1.py
Docs\README_CANDIDATE_SURVIVABILITY_v19_1_PHASE4.md
```

Restore the previous `betfair_edge_bot.py` and `strategy_config.json` from git.
Generated outputs may be deleted from `Exports\CandidateSurvivability_v19_1\`.
