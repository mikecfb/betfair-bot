# Betfair v16.13 UK/IRE Adaptive Execution State Engine

## Purpose

This is a research-only execution-state classifier for the UK/IRE Betfair trading project.

It does **not** place bets, call the Betfair API, alter scanner configuration, modify the database, or change paper-trading behaviour.

It attempts to answer one narrow question:

> Are there specific execution states where the remaining behavioural edge survives realistic execution conditions?

## What it analyses

The engine reads existing replay/execution exports from `Exports/`:

Preferred input order:

1. `uk_ire_queue_execution_detail_v16_12.csv` if available
2. `uk_ire_execution_realism_detail_v16_11.csv` if available
3. `uk_ire_delayed_entry_replay_v16_10.csv` as fallback

It can also use available fields from `trade_replay_detail.csv`.

## What it models

The engine creates transparent, non-live estimates for:

- spread stability
- spread compression
- liquidity depth
- liquidity acceleration
- queue depletion velocity
- price persistence vs adverse path
- clean fill likelihood
- exit success likelihood
- slippage risk
- adverse selection risk
- execution-adjusted expectancy

It classifies each row into:

- `EXECUTION_FAVOURABLE`
- `EXECUTION_NEUTRAL`
- `EXECUTION_HOSTILE`

## Outputs

Run output files are written to `Exports/`:

- `uk_ire_execution_state_detail_v16_13.csv`
- `uk_ire_execution_state_summary_v16_13.csv`
- `uk_ire_execution_state_walk_forward_v16_13.csv`
- `uk_ire_execution_state_dashboard_v16_13.json`
- `uk_ire_execution_state_recommendations_v16_13.json`
- `uk_ire_execution_state_api_compliance_v16_13.json`

## Installation with Git

From project root:

```powershell
cd C:\Users\mikec\betfair-bot
git checkout -b uk-ire-execution-state-v16-13
```

Extract this ZIP into:

```text
C:\Users\mikec\betfair-bot
```

Run:

```powershell
.\.venv\Scripts\activate
python run_uk_ire_execution_state_engine_v16_13.py
```

Verify:

```powershell
python Verify_UK_IRE_Execution_State_Engine_v16_13.py
```

Inspect:

```powershell
Get-Content Exports\uk_ire_execution_state_recommendations_v16_13.json
Import-Csv Exports\uk_ire_execution_state_summary_v16_13.csv | Select-Object -First 20
```

## Git commit guidance

Commit only source/docs:

```powershell
git add uk_ire_execution_state_engine_v16_13
git add run_uk_ire_execution_state_engine_v16_13.py
git add Verify_UK_IRE_Execution_State_Engine_v16_13.py
git add Run_UK_IRE_Execution_State_Engine_v16_13.bat
git add README_UK_IRE_EXECUTION_STATE_ENGINE_v16_13.md
git add Docs/UK_IRE_EXECUTION_STATE_ENGINE_v16_13.md
git commit -m "Add UK IRE execution state engine v16.13"
git push -u origin uk-ire-execution-state-v16-13
```

Do **not** commit generated `Exports/*.csv`, lock files, DB files, or runtime state.

## Honest limitation

This engine still estimates queue/fill behaviour from replay and execution summaries. It is **not** equivalent to full ladder-depth reconstruction. It is a research gate, not a deployment trigger.
