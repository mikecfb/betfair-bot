# Betfair Research Platform v19.1 Phase 3
## Adaptive Cadence Elasticity

Research-only additive upgrade that extends Phase 2 market routing with pressure-sensitive cadence elasticity.

## Adds

- `Engines/cadence_elasticity_v19_1.py`
- patched `Engines/market_router_v19_1.py`
- `run_cadence_elasticity_v19_1.py`
- `Verify_Cadence_Elasticity_v19_1_Phase3.py`
- `cadence_elasticity_v19_1` section in `strategy_config.json`

## Safety

This upgrade does not:

- call Betfair API directly
- place, cancel, replace or manage orders
- modify the trading database
- introduce streaming
- introduce multiprocessing or async rewrites

It writes telemetry under:

```text
Exports\CadenceElasticity_v19_1\
```

## Validation

```powershell
python Verify_Cadence_Elasticity_v19_1_Phase3.py
```

## Runtime inspection

```powershell
python run_cadence_elasticity_v19_1.py
```

## Expected behaviour

- Per-market intervals contract during execution-window and replay-critical pressure.
- Low-priority intervals expand during saturation.
- Burst telemetry is smoothed and capped.
- Continuity density and fragmentation risk are exported.
- Phase 2 router remains the scanner insertion point.

## Rollback

Restore the previous Phase 2 versions of:

```text
Engines\market_router_v19_1.py
strategy_config.json
```

Then delete:

```text
Engines\cadence_elasticity_v19_1.py
run_cadence_elasticity_v19_1.py
Verify_Cadence_Elasticity_v19_1_Phase3.py
Docs\README_CADENCE_ELASTICITY_v19_1_PHASE3.md
Exports\CadenceElasticity_v19_1\
```
