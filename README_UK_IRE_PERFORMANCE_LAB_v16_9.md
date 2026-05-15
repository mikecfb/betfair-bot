# UK/IRE Performance Lab v16.9

Research-only upgrade for the Betfair bot.

## What this adds

v16.9 builds the next performance-analysis layer after the v16.8 confirmation gate.

It does **not** place bets, call the Betfair API, alter paper-trading behaviour, or change the database.

It creates:

- delayed-entry replay simulations
- spread and market-structure suppression analysis
- entry-quality scoring
- paper-trade dashboard summary outputs
- an optional Streamlit dashboard panel helper

## Why this matters

The current evidence suggests the bot detects genuine directional behaviour, but often enters too early and suffers adverse movement before the price move develops.

This lab tests whether waiting 15, 30, 45, 60 or 90 seconds after signal detection improves:

- target-first rate
- stop-first rate
- max adverse excursion
- final ticks
- market-structure filtering

## Install using Git

From the bot root:

```powershell
cd C:\Users\mikec\betfair-bot
git checkout -b uk-ire-performance-lab-v16-9
```

Extract the ZIP contents into:

```text
C:\Users\mikec\betfair-bot
```

## Run

```powershell
.\.venv\Scripts\activate
python run_uk_ire_performance_lab_v16_9.py
```

or double-click:

```text
Run_UK_IRE_Performance_Lab_v16_9.bat
```

## Expected outputs

```text
Exports\uk_ire_delayed_entry_candidates_v16_9.csv
Exports\uk_ire_delayed_entry_gate_summary_v16_9.csv
Exports\uk_ire_paper_trade_dashboard_summary_v16_9.json
Exports\uk_ire_paper_trade_dashboard_segments_v16_9.csv
```

## Dashboard improvement

The ZIP includes:

```text
dashboard_uk_ire_paper_trade_panel_v16_9.py
```

This is an optional Streamlit panel helper. Do **not** paste it blindly into the main dashboard.

After the lab runs correctly, the panel can be imported into the dashboard with:

```python
from dashboard_uk_ire_paper_trade_panel_v16_9 import render_uk_ire_paper_trade_panel_v16_9
render_uk_ire_paper_trade_panel_v16_9()
```

This adds a clearer paper-trade view:

- closed P/L
- closed trade count
- delayed-entry replay count
- blocked market-structure count
- best delayed-entry windows
- top performance segments

## Git commit, only after testing

```powershell
git add uk_ire_performance_lab_v16_9
git add run_uk_ire_performance_lab_v16_9.py
git add Run_UK_IRE_Performance_Lab_v16_9.bat
git add dashboard_uk_ire_paper_trade_panel_v16_9.py
git add README_UK_IRE_PERFORMANCE_LAB_v16_9.md
git add Docs\UK_IRE_PERFORMANCE_LAB_v16_9.md
git add TEST_RESULTS_UK_IRE_PERFORMANCE_LAB_v16_9.txt
git commit -m "Add UK/IRE performance lab v16.9"
git push -u origin uk-ire-performance-lab-v16-9
```

Do **not** add generated exports, lock files, database files, WAL/SHM files, or old payload folders.

## Current research interpretation

Use v16.9 to decide whether v17 should become:

- a stricter paper-trade gate
- a delayed-entry simulator
- a spread-suppression engine
- or a dashboard-only intelligence layer

Recommended next step: dashboard-only/research-only until walk-forward replay validates profitability after commission and realistic exit assumptions.
