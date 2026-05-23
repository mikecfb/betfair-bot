# Live Shadow Paper Trader & Daily Operational Intelligence v19.1

## Purpose

This phase adds a research-only live shadow paper trader that observes current scanner outputs and produces daily operational intelligence.

It is designed to answer one plain question:

> Would the current advanced platform have made or lost money under live-like conditions today?

It does **not** maximise trade frequency. It measures survivability, realistic profitability, governance effectiveness and operational stability.

## Safety Position

This phase is additive and isolated.

It does **not**:

- place live bets
- call Betfair order placement endpoints
- alter scanner logic
- alter cadence logic
- alter strategy_config.json
- alter DB schema
- update production paper-trade tables
- mutate existing paper trader behaviour

It writes only to:

```text
Exports/LiveShadowPaperTrader_v19_1/
```

## Files Added

```text
Engines/live_shadow_paper_trader_v19_1.py
Dashboards/live_shadow_operational_dashboard_v19_1.py
run_live_shadow_paper_trader_v19_1.py
Verify_Live_Shadow_Paper_Trader_v19_1.py
Launch_Live_Shadow_Paper_Trader_v19_1.bat
Launch_Live_Shadow_Dashboard_v19_1.bat
Docs/README_LIVE_SHADOW_PAPER_TRADER_v19_1.md
TEST_RESULTS_LIVE_SHADOW_PAPER_TRADER_v19_1.txt
```

## How The Architecture Works

### 1. Candidate observation

The engine reads live/recent candidate evidence from existing sources, including where available:

```text
betfair_trading_lab.db:candidates
betfair_trading_lab.db:paper_trades
Exports/hotlist_candidates_v16_3.csv
Exports/candidate_memory_v16_3.csv
Exports/CandidateSurvivability_v19_1/candidate_survivability_states_v19_1.csv
```

The database is opened read-only where supported.

### 2. Realistic shadow execution

For each candidate, the engine estimates whether it would have been realistically shadow-backable using only scan-time fields such as:

- best back price
- best lay price
- spread ticks
- back/lay size
- total matched
- minutes to start
- behavioural family
- existing watch/quality scores

The engine avoids hindsight entry prices. It uses the candidate’s observed scan-time price, with conservative slippage for partial fill cases.

### 3. Shadow ledger

Each accepted/rejected observation is written to an isolated ledger:

```text
live_shadow_trade_ledger_v19_1.csv
```

Trades can be:

- `SHADOW_BACKABLE`
- `SHADOW_PARTIAL_FILL`
- `SHADOW_REJECTED_OBSERVE_ONLY`

### 4. Settlement handling

The engine settles target/stop trades using later price snapshots where available.

If a race has passed and no reliable result/winner feed is available, it marks the race as unresolved and applies a conservative unresolved-result loss. This is intentionally cautious.

Backed-runner win/loss remains `UNKNOWN` unless a genuine race-result feed/export becomes available.

This avoids confusing:

- a profitable trade
- with actually backing the race winner

Those are not the same thing, despite what spreadsheet gamblers tell themselves at 2am.

### 5. Daily intelligence

Daily output includes:

- candidates identified
- shadow trades taken
- closed trades
- profitable trades
- strike rate
- realistic P&L
- worst drawdown
- best/worst family
- operational verdict

Main files:

```text
daily_operational_report_v19_1.csv
daily_operational_report_v19_1.json
daily_plain_english_report_v19_1.md
longitudinal_daily_progression_v19_1.csv
family_performance_v19_1.csv
governance_effectiveness_v19_1.csv
```

## Launch Order

1. Start the scanner normally.
2. Confirm scanner is collecting live candidates/snapshots.
3. Run the verifier:

```powershell
python Verify_Live_Shadow_Paper_Trader_v19_1.py
```

4. Run once:

```powershell
python run_live_shadow_paper_trader_v19_1.py --once
```

5. Run continuously:

```powershell
python run_live_shadow_paper_trader_v19_1.py --watch --interval 60
```

6. Launch dashboard:

```powershell
streamlit run Dashboards/live_shadow_operational_dashboard_v19_1.py --server.port 8522
```

Or use:

```text
Launch_Live_Shadow_Paper_Trader_v19_1.bat
Launch_Live_Shadow_Dashboard_v19_1.bat
```

## Dashboard Interpretation

The dashboard is designed as mission control, not academic spreadsheet hell.

Key items:

- **Status**: daily verdict
- **Candidates**: live candidate observations seen
- **Shadow trades**: realistic trades the system would have taken
- **Realistic P&L**: settled shadow profit/loss
- **Worst drawdown**: daily survivability pressure
- **Winner feed**: whether actual race winner tracking is available

## Known Limitations

1. Winner tracking needs a reliable race result source. Without that, `backed_runner_won` remains `UNKNOWN`.
2. Execution realism is modelled from available scanner/export fields. It is not a confirmed Betfair fill.
3. The system is conservative when settlement is unresolved after race start.
4. This phase measures live-like shadow performance. It is not proof of live profitability.

## Rollback

To remove this phase, delete only:

```text
Engines/live_shadow_paper_trader_v19_1.py
Dashboards/live_shadow_operational_dashboard_v19_1.py
run_live_shadow_paper_trader_v19_1.py
Verify_Live_Shadow_Paper_Trader_v19_1.py
Launch_Live_Shadow_Paper_Trader_v19_1.bat
Launch_Live_Shadow_Dashboard_v19_1.bat
Docs/README_LIVE_SHADOW_PAPER_TRADER_v19_1.md
Exports/LiveShadowPaperTrader_v19_1/
```

No scanner, cadence, config, DB schema or execution files are modified.

## Recommended Next Research Priorities

1. Add a reliable race result/winner feed.
2. Improve settlement confidence by linking market closure data.
3. Compare live shadow trades against advanced v19.1 replay outputs.
4. Add rolling 7/14/30 day performance confidence bands.
5. Freeze feature expansion until at least several weeks of live shadow data exists.
