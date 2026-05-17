# Betfair v16.10 - UK/IRE Delayed Entry Replay Lab

Research-only Phase 2 module for testing whether the bot should wait before entering paper trades after an initial signal.

## What it does

This module replays existing UK/IRE trade paths and compares delayed-entry scenarios:

- 0 seconds
- 15 seconds
- 30 seconds
- 45 seconds
- 60 seconds
- 90 seconds

It estimates whether delayed confirmation improves:

- target-first rate
- stop-first rate
- max favourable excursion
- max adverse excursion
- final ticks after entry
- spread quality at delayed entry
- candidate suppression decisions

## What it does NOT do

It does **not**:

- place live bets
- place paper trades
- call the Betfair API
- modify the database
- change scanner settings
- change existing dashboard files automatically

This is deliberately research-only, because apparently we are trying not to turn a promising bot into a spreadsheet-shaped wood chipper.

## Required input files

Place these in `Exports` if they are not already there:

- `trade_replay_detail.csv` required
- `trade_replay_summary.csv` recommended
- `trade_lifecycle_detail.csv` recommended

The tool also falls back to project root if your older files are stored there.

## GitHub install workflow

From project root:

```powershell
cd C:\Users\mikec\betfair-bot
.\.venv\Scripts\activate
git checkout main
git pull
git checkout -b uk-ire-delayed-entry-replay-v16-10
```

Extract this ZIP into:

```text
C:\Users\mikec\betfair-bot
```

Then run:

```powershell
python run_uk_ire_delayed_entry_replay_v16_10.py
```

## Output files

Created in `Exports`:

- `uk_ire_delayed_entry_replay_v16_10.csv`
- `uk_ire_delay_summary_v16_10.csv`
- `uk_ire_delay_segment_summary_v16_10.csv`
- `uk_ire_delayed_entry_recommendations_v16_10.json`

## Dashboard helper

A read-only Streamlit helper is included:

```text
dashboard_uk_ire_delayed_entry_panel_v16_10.py
```

It does not patch your dashboard automatically. To use later, import:

```python
from dashboard_uk_ire_delayed_entry_panel_v16_10 import render_uk_ire_delayed_entry_panel
```

and call:

```python
render_uk_ire_delayed_entry_panel("Exports")
```

We should only wire this into the main dashboard after confirming the output is useful on your real project data.

## Test before commit

Run:

```powershell
python run_uk_ire_delayed_entry_replay_v16_10.py
python -m py_compile uk_ire_delayed_entry_replay_v16_10\uk_ire_delayed_entry_replay.py
Get-Content Exports\uk_ire_delayed_entry_recommendations_v16_10.json
Import-Csv Exports\uk_ire_delay_summary_v16_10.csv | Select-Object -First 10
```

Commit only source/docs, not generated outputs:

```powershell
git add uk_ire_delayed_entry_replay_v16_10
git add run_uk_ire_delayed_entry_replay_v16_10.py
git add Run_UK_IRE_Delayed_Entry_Replay_v16_10.bat
git add dashboard_uk_ire_delayed_entry_panel_v16_10.py
git add README_UK_IRE_DELAYED_ENTRY_REPLAY_v16_10.md
git add Docs/UK_IRE_DELAYED_ENTRY_REPLAY_v16_10.md
git add TEST_RESULTS_UK_IRE_DELAYED_ENTRY_REPLAY_v16_10.txt
git commit -m "Add UK IRE delayed entry replay lab v16.10"
git push -u origin uk-ire-delayed-entry-replay-v16-10
```

## Interpretation rule

If a delayed entry improves final ticks and reduces stop-first rate versus 0 seconds, that supports confirmation-before-entry.

If the best delay changes wildly between datasets, keep collecting and do not wire it into paper trading yet.

## Research basis

This implementation follows the project finding that many candidate paths show both target and stop interaction. It tests whether the initial signal is valid but too early. Published exchange-market research supports this type of approach: short-horizon exchange forecasting depends on high-frequency time-series processing and market-depth state, while horse-racing odds can show mean-reverting dynamics from herding/informed-bettor interactions. Betting exchanges also share market microstructure features with financial exchanges, where execution timing and market state quality must be separated from signal discovery.
