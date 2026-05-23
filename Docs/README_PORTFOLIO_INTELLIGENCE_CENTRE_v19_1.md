# Portfolio Intelligence & Comparative Research Control Centre v19.1

## Purpose

This is a research-only Streamlit dashboard for plain-English portfolio intelligence.

It reads existing v19.1 CSV/JSON exports and explains performance in a way a normal human can understand, a shocking innovation in analytics.

## What it answers

- What profit/loss did the early-stage bot produce?
- What profit/loss does the current advanced bot produce?
- Did the current advanced version improve or worsen?
- What drawdown did it suffer?
- Did governance help?
- Which behavioural families look strongest or most fragile?
- What is the current research verdict?

## Safety boundaries

This package does **not**:

- place bets
- connect to Betfair
- import betfairlightweight
- open or write the SQLite database
- modify scanner logic
- modify cadence logic
- modify execution logic
- modify paper trader logic
- modify strategy_config.json
- write production trade tables

## Files installed

```text
Dashboards/portfolio_intelligence_centre_v19_1.py
run_portfolio_intelligence_centre_v19_1.py
Verify_Portfolio_Intelligence_Centre_v19_1.py
Launch_Portfolio_Intelligence_Centre_v19_1.bat
Docs/README_PORTFOLIO_INTELLIGENCE_CENTRE_v19_1.md
TEST_RESULTS_PORTFOLIO_INTELLIGENCE_CENTRE_v19_1.txt
```

## Install

Extract the zip into:

```text
C:\Users\mikec\betfair-bot
```

Allow it to merge folders if asked. It should only add the listed files.

## Verify

From PowerShell:

```powershell
cd C:\Users\mikec\betfair-bot
.\.venv\Scripts\activate
python Verify_Portfolio_Intelligence_Centre_v19_1.py
```

Expected result:

```text
Verification PASS
```

## Launch

```powershell
python run_portfolio_intelligence_centre_v19_1.py
```

Or double-click:

```text
Launch_Portfolio_Intelligence_Centre_v19_1.bat
```

Dashboard URL:

```text
http://localhost:8521
```

## Dashboard modes

### Command Mode

Plain-English mode for humans:

- early-stage profit/loss
- current advanced bot profit/loss
- improvement or deterioration
- worst drawdown
- collapse risk
- simple progression chart
- family leaderboard
- governance comparison

### Research Mode

Detailed export diagnostics:

- export folder status
- full extracted phase table
- raw JSON verdicts
- raw CSV previews
- curve diagnostics

## Missing export handling

If an export folder, CSV, JSON file, or column is missing, the dashboard keeps running and shows a clear warning instead of crashing. Apparently that is preferable to software falling over like a fainting goat.

## Rollback

Delete these files:

```text
Dashboards/portfolio_intelligence_centre_v19_1.py
run_portfolio_intelligence_centre_v19_1.py
Verify_Portfolio_Intelligence_Centre_v19_1.py
Launch_Portfolio_Intelligence_Centre_v19_1.bat
Docs/README_PORTFOLIO_INTELLIGENCE_CENTRE_v19_1.md
TEST_RESULTS_PORTFOLIO_INTELLIGENCE_CENTRE_v19_1.txt
```

No database, scanner, strategy, or execution files are changed.
