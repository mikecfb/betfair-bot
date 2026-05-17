# Betfair Research Platform v19.1 Phase 5
## Signal Maturation Intelligence

Phase 5 adds a research-only maturation layer that models how early behavioural pressure evolves into, stalls before, or falsely appears to become execution-quality market structure.

It does **not**:
- place live bets
- open paper trades
- call the Betfair API
- loosen existing execution gates
- mutate the database schema
- replace routing, cadence elasticity, replay priority, or Phase 4 survivability

## Files added or patched

- `Engines/signal_maturation_v19_1.py`
- `run_signal_maturation_v19_1.py`
- `Verify_Signal_Maturation_v19_1_Phase5.py`
- `Docs/README_SIGNAL_MATURATION_v19_1_PHASE5.md`
- `betfair_edge_bot.py` patched to call Phase 5 after Phase 4 survivability
- `strategy_config.json` extended with `signal_maturation_v19_1`

## Outputs

Phase 5 writes to:

`Exports/SignalMaturation_v19_1/`

Expected outputs:

- `signal_maturation_states_v19_1.csv`
- `signal_maturation_transition_events_v19_1.csv`
- `signal_maturation_status_v19_1.json`
- `signal_maturation_model_summary_v19_1.json`
- `false_maturation_diagnostics_v19_1.csv`
- `execution_readiness_forecast_v19_1.csv`
- `historical_replay_maturation_comparison_v19_1.json`
- `signal_maturation_state_v19_1.json`

## Maturation states

- `CHAOTIC_EMERGENCE`
- `EARLY_PERSISTENCE`
- `LIQUIDITY_FORMING`
- `SPREAD_COMPRESSING`
- `EXECUTION_ELIGIBLE`
- `EXECUTION_WINDOW`
- `POST_PEAK_DECAY`
- `FALSE_MATURATION`
- `STALLED_SIGNAL`

## Validation

Run:

```powershell
python Verify_Signal_Maturation_v19_1_Phase5.py
```

Then run the direct research layer:

```powershell
python run_signal_maturation_v19_1.py
```

Then run the scanner:

```powershell
python betfair_edge_bot.py
```

Look for:

```text
Signal maturation v19.1:
```

## How to judge effectiveness

Good signs:

- `FALSE_MATURATION` appears for violent, illiquid, wide-spread movement.
- `CHAOTIC_EMERGENCE` appears for early pressure that is behavioural but not executable.
- `LIQUIDITY_FORMING` and `SPREAD_COMPRESSING` appear before `EXECUTION_ELIGIBLE`.
- `EXECUTION_WINDOW` remains rare and clean.
- `execution_readiness_forecast_v19_1.csv` does not explode with garbage.
- Existing paper-trade gates remain unchanged.
- Routing and cadence elasticity remain stable.

Bad signs:

- everything becomes execution eligible
- wide-spread, low-liquidity chaos is promoted as clean maturation
- candidate spam increases without better structure
- Phase 3 continuity metrics degrade
- paper-trade safety is weakened

## Rollback

Use Git:

```powershell
git status
git restore betfair_edge_bot.py strategy_config.json
git rm Engines\signal_maturation_v19_1.py run_signal_maturation_v19_1.py Verify_Signal_Maturation_v19_1_Phase5.py Docs\README_SIGNAL_MATURATION_v19_1_PHASE5.md
```

Or revert the commit if committed:

```powershell
git revert <commit_hash>
```
