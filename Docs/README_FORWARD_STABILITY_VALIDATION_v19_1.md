
# Forward Stability Validation v19.1

## Objective

Answer:

> Do the discovered structural edge families remain stable under forward-like validation, or were they just retrospective artefacts?

## Scope

Additive research-only validation layer.

Does not modify:
- scanner
- router
- cadence elasticity
- expectancy validation
- execution friction
- continuation entry optimisation
- survivable scale expansion
- structural classification expansion
- paper trading
- database schema
- strategy config

## Files

- `Engines/forward_stability_validation_v19_1.py`
- `run_forward_stability_validation_v19_1.py`
- `Verify_Forward_Stability_Validation_v19_1.py`

## Run

```powershell
python Verify_Forward_Stability_Validation_v19_1.py
python run_forward_stability_validation_v19_1.py
```

## Output folder

`Exports/ForwardStabilityValidation_v19_1/`

## Key outputs to inspect first

1. `forward_validation_go_no_go_v19_1.json`
2. `family_forward_stability_summary_v19_1.csv`
3. `forward_expectancy_decay_report_v19_1.csv`
4. `family_promotion_retention_recommendations_v19_1.csv`
5. `family_by_region_matrix_v19_1.csv`
6. `family_by_regime_matrix_v19_1.csv`

## Good signs

- TIGHT_SPREAD_PERSISTENCE remains positive in forward slice
- LOW_MAE_CONTINUATION remains positive with enough rows
- expectancy decay is low or moderate
- MAE/spread drift remains controlled
- families survive across more than one region/regime

## Bad signs

- forward expectancy collapses
- positive results exist only in tiny forward samples
- AUS or low-liquidity regimes destroy the edge
- MAE/spread drift increases sharply
- most families need demotion or more data
