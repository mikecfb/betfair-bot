# AUS Region Lab v16.7

Research-only AUS behavioural analysis for the Betfair bot project.

## What it does

- Reads existing `Exports/regional_research_candidates.csv`.
- Filters AUS only.
- Builds runner timelines.
- Adds price, spread, liquidity, favourite-rank and momentum features.
- Creates forward labels where repeated runner observations exist.
- Classifies AUS behavioural regimes.
- Produces strategy hypotheses and a paper-trading readiness gate.

## What it does NOT do

- No live betting.
- No order placement.
- No Betfair API calls.
- No modification of databases or scanner state.

## Files written

Into `Exports/`:

- `aus_runner_timelines_v16_7.csv`
- `aus_regime_summary_v16_7.csv`
- `aus_strategy_hypotheses_v16_7.csv`
- `aus_readiness_report_v16_7.json`

## Install

Extract this ZIP into `C:\Users\mikec\betfair-bot`.

Recommended Git workflow:

```powershell
git checkout -b aus-region-lab-v16-7
```

Then run:

```powershell
Run_AUS_Region_Lab_v16_7.bat
```

If satisfied:

```powershell
git add aus_region_lab_v16_7 run_aus_region_lab_v16_7.py Run_AUS_Region_Lab_v16_7.bat README_AUS_REGION_LAB_v16_7.md
git commit -m "Add AUS region behavioural lab v16.7"
```

## How to interpret readiness

The readiness gate stays closed unless there are enough AUS rows, markets, scan timestamps, runner continuity and forward-label coverage. This is deliberate. It stops the project from enabling paper trading on exciting-looking but statistically flimsy behaviour.
