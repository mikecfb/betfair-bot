
# Continuation Quality & Entry Optimisation v19.1

## Purpose

Research-only continuation and entry-quality analysis layer.

This phase asks:

> Can we reduce MAE and spread destruction enough to isolate entry-worthy continuation structures, especially within CALM_PERSISTENCE?

It does not:
- call Betfair API
- place orders
- open paper trades
- change scanner behaviour
- change routing behaviour
- change paper-trading gates
- modify database rows

## Files

- `Engines/continuation_entry_optimisation_v19_1.py`
- `run_continuation_entry_optimisation_v19_1.py`
- `Verify_Continuation_Entry_Optimisation_v19_1.py`

## Run

```powershell
python Verify_Continuation_Entry_Optimisation_v19_1.py
python run_continuation_entry_optimisation_v19_1.py
```

## Outputs

Generated under:

`Exports/ContinuationEntryOptimisation_v19_1/`

Required outputs:

- `continuation_entry_status_v19_1.json`
- `continuation_quality_scores_v19_1.csv`
- `entry_timing_optimisation_summary_v19_1.csv`
- `entry_timing_by_archetype_v19_1.csv`
- `confirmation_delay_cost_analysis_v19_1.csv`
- `mae_reduction_gate_simulation_detail_v19_1.csv`
- `mae_reduction_gate_simulation_summary_v19_1.csv`
- `gate_quality_vs_sample_loss_analysis_v19_1.csv`
- `archetype_entry_profiles_v19_1.csv`
- `archetype_entry_risk_map_v19_1.csv`
- `entry_readiness_states_v19_1.csv`
- `entry_readiness_transition_events_v19_1.csv`
- `continuation_entry_model_summary_v19_1.json`
- `continuation_entry_go_no_go_v19_1.json`

## Interpretation

Focus first on:

1. `mae_reduction_gate_simulation_summary_v19_1.csv`
2. `archetype_entry_profiles_v19_1.csv`
3. `entry_readiness_transition_events_v19_1.csv`
4. `continuation_entry_go_no_go_v19_1.json`

The best signs are:
- strict spread/MAE gates improve expectancy without deleting nearly everything
- CALM_PERSISTENCE and ORDERLY_LIQUIDITY_ACCUMULATION rank above volatile structures
- ENTRY_CANDIDATE_SHADOW has better expectancy and lower MAE than NOT_READY
- continuation quality bands show monotonic improvement

The bad signs are:
- all gates remain negative
- positive gates retain tiny samples only
- volatile archetypes dominate entry candidates
- MAE remains high even in strict gates

## Rollback

Delete or ignore:
- `Engines/continuation_entry_optimisation_v19_1.py`
- `run_continuation_entry_optimisation_v19_1.py`
- `Verify_Continuation_Entry_Optimisation_v19_1.py`
- `Exports/ContinuationEntryOptimisation_v19_1/`

No runtime systems are modified.
