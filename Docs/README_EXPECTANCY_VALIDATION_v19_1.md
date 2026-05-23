# v19.1 Phase 1: Expectancy Validation Engine

## Objective

Determine whether currently detected behavioural structures retain positive expectancy under realistic replay and execution conditions.

This phase transitions the platform from:

```text
behaviour detection
```

to:

```text
behaviour-to-expectancy validation
```

It is deliberately additive and research-only. It does **not** call Betfair, place orders, open paper trades, modify the database, loosen execution gates, or change routing/cadence behaviour.

## Files added

```text
Engines/expectancy_validation_engine_v19_1.py
run_expectancy_validation_v19_1.py
Verify_Expectancy_Validation_v19_1.py
Docs/README_EXPECTANCY_VALIDATION_v19_1.md
TEST_RESULTS_EXPECTANCY_VALIDATION_v19_1.txt
strategy_config_EXPECTANCY_VALIDATION_v19_1_SNIPPET.json
Core/State/v19_1_expectancy_verify/*
```

## Inputs read

The engine looks for existing project exports in normal project locations and also at project root for compatibility with copied files:

```text
Exports/CandidateSurvivability_v19_1/candidate_survivability_states_v19_1.csv
Exports/SignalMaturation_v19_1/signal_maturation_transition_events_v19_1.csv
Exports/RegionalCollection_v14_2/regional_research_candidates.csv
quality_outcome_validation_detail.csv
trade_lifecycle_detail.csv
trade_replay_detail.csv
regional_research_candidates.csv
candidate_survivability_states_v19_1.csv
signal_maturation_transition_events_v19_1.csv
```

Missing inputs are reported honestly in the status JSON. The engine does not invent outcome labels.

## Outputs written

```text
Exports/ExpectancyValidation_v19_1/expectancy_validation_status_v19_1.json
Exports/ExpectancyValidation_v19_1/expectancy_validation_events_v19_1.csv
Exports/ExpectancyValidation_v19_1/expectancy_archetype_summary_v19_1.csv
Exports/ExpectancyValidation_v19_1/expectancy_excursion_analysis_v19_1.csv
Exports/ExpectancyValidation_v19_1/expectancy_execution_quality_v19_1.csv
Exports/ExpectancyValidation_v19_1/expectancy_continuation_profiles_v19_1.csv
Exports/ExpectancyValidation_v19_1/expectancy_replay_survivability_v19_1.csv
Exports/ExpectancyValidation_v19_1/expectancy_model_summary_v19_1.json
Exports/ExpectancyValidation_v19_1/expectancy_go_no_go_v19_1.json
```

## What it measures

Per behavioural event, the engine derives:

- deterministic archetype
- behaviour quality score
- execution quality score
- execution viability
- maximum favourable excursion where labels exist
- maximum adverse excursion where labels exist
- final ticks where labels exist
- assumed execution cost in ticks
- expectancy after costs where labels exist
- positive/negative expectancy classification
- whether the row is behaviourally interesting but non-executable

## Deterministic archetypes

Initial rule-based archetypes include:

```text
CALM_PERSISTENCE
ORDERLY_LIQUIDITY_ACCUMULATION
COMPRESSION_LED_CONTINUATION
LATE_ACCELERATION
CHAOTIC_SPIKE
FALSE_BREAKOUT_RISK
VOLATILE_FRAGMENT
POST_PEAK_DECAY
UNCLASSIFIED_RESEARCH
```

This is not black-box machine learning. It is transparent state separation for research.

## Commands

From the project root:

```powershell
python Verify_Expectancy_Validation_v19_1.py
python run_expectancy_validation_v19_1.py
```

Optional direct module run:

```powershell
python Engines\expectancy_validation_engine_v19_1.py --root C:\Users\mikec\betfair-bot
```

## Expected verification output

```text
Verification PASS: v19.1 Phase 1 Expectancy Validation Engine generated deterministic, research-only expectancy outputs.
```

## Configuration

The engine has safe defaults. To make the defaults explicit, merge the contents of:

```text
strategy_config_EXPECTANCY_VALIDATION_v19_1_SNIPPET.json
```

into `strategy_config.json` if you want config-visible governance.

## Safety guarantees

The status JSON includes:

```json
{
  "calls_betfair_api": false,
  "places_orders": false,
  "opens_paper_trades": false,
  "loosens_execution_gates": false,
  "modifies_database_schema": false,
  "modifies_database_rows": false,
  "research_only": true
}
```

## Success criteria

This phase is successful if it shows, honestly, whether any behavioural structures are positive after execution costs and adverse excursion.

Success is **not** more candidates, more dashboards, or prettier analytics. Humanity will survive without another glossy table.

## Rollback

Delete or ignore these additive files:

```text
Engines/expectancy_validation_engine_v19_1.py
run_expectancy_validation_v19_1.py
Verify_Expectancy_Validation_v19_1.py
Docs/README_EXPECTANCY_VALIDATION_v19_1.md
TEST_RESULTS_EXPECTANCY_VALIDATION_v19_1.txt
strategy_config_EXPECTANCY_VALIDATION_v19_1_SNIPPET.json
Exports/ExpectancyValidation_v19_1/
Core/State/v19_1_expectancy_verify/
```

No database rollback is required because the phase does not modify the database.
