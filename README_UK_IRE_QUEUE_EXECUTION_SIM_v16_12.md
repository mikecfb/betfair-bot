# Betfair v16.12 UK/IRE Queue-Aware Execution Simulator

## Purpose

This is a **research-only** execution realism module. It does not place bets, does not call the Betfair API, does not change paper trading, and does not write to the database.

It estimates whether UK/IRE delayed-entry signals survive realistic queue-aware execution assumptions:

- estimated queue position
- queue depletion velocity
- passive entry fill probability
- partial fills
- exit fill probability
- latency penalty
- slippage
- adverse selection
- commission/friction allowance
- segment-level executable expectancy

## Why this exists

v16.10 showed delayed entry improves frictionless replay results.  
v16.11 showed ordinary execution friction destroys most of that edge.

v16.12 asks the stricter question:

> Does anything survive once queue position and fill probability are modelled?

## Required inputs

These must already exist in `Exports`:

- `trade_replay_detail.csv`
- `trade_replay_summary.csv`
- `trade_lifecycle_detail.csv`
- `uk_ire_delayed_entry_replay_v16_10.csv`
- `uk_ire_delay_summary_v16_10.csv`
- `uk_ire_delay_segment_summary_v16_10.csv`

## Install using Git

From project root:

```powershell
git checkout -b uk-ire-queue-execution-v16-12
```

Extract this ZIP into:

```text
C:\Users\mikec\betfair-bot
```

## Run

```powershell
.\.venv\Scripts\activate
python run_uk_ire_queue_execution_sim_v16_12.py
```

## Outputs

Written to `Exports`:

- `uk_ire_queue_execution_detail_v16_12.csv`
- `uk_ire_queue_execution_summary_v16_12.csv`
- `uk_ire_queue_segment_summary_v16_12.csv`
- `uk_ire_queue_robust_segments_v16_12.csv`
- `uk_ire_queue_execution_recommendations_v16_12.json`
- `uk_ire_queue_execution_api_compliance_v16_12.json`

## How to judge results

Do not judge by the best tiny segment. Humans enjoy tiny perfect samples because the brain is defective statistical hardware.

Start with:

```powershell
Get-Content Exports\uk_ire_queue_execution_recommendations_v16_12.json
```

Then:

```powershell
Import-Csv Exports\uk_ire_queue_execution_summary_v16_12.csv | Select-Object -First 20
Import-Csv Exports\uk_ire_queue_robust_segments_v16_12.csv | Select-Object -First 20
```

Key metrics:

- `avg_net_queue_realistic_ticks`
- `positive_net_rate`
- `entry_fill_probability`
- `partial_fill_ratio`
- `exit_fill_probability`
- `queue_execution_verdict`
- `executable_rate`

## Deployment gate

Do **not** wire this into paper trading unless all are true on unseen data:

- at least 500 UK/IRE trade paths
- positive base and conservative expectancy in the same segment
- executable pool positive net rate above 50%
- average queue-adjusted net ticks above +0.10
- no dependence on tiny segments with fewer than 30 trades

## Git commit suggestion

After testing:

```powershell
git add uk_ire_queue_execution_sim_v16_12
git add run_uk_ire_queue_execution_sim_v16_12.py
git add Run_UK_IRE_Queue_Execution_Sim_v16_12.bat
git add README_UK_IRE_QUEUE_EXECUTION_SIM_v16_12.md
git add Docs/UK_IRE_QUEUE_EXECUTION_SIM_v16_12.md
git add Verify_UK_IRE_Queue_Execution_Sim_v16_12.py
git add TEST_RESULTS_UK_IRE_QUEUE_EXECUTION_SIM_v16_12.txt
git commit -m "Add UK IRE queue-aware execution simulator v16.12"
git push -u origin uk-ire-queue-execution-v16-12
```

Do not commit generated `Exports` unless deliberately archiving a research run.
