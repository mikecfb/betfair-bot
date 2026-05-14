# Betfair Bot v16.5 Clean Rebuild

## What this installs

v16.5 is a clean stabilisation build. It keeps the platform research-only and paper-only, then adds a behavioural Race Radar layer so the dashboard can show upcoming races, watched runners and candidate counts in a more useful way.

It does **not** enable live betting.

It does **not** place Betfair orders.

It does **not** require a live paid API key.

Human civilisation may continue, regrettably.

## Main changes

### 1. New command centre

Installed as:

```text
Dashboards\executive_command_centre_v16_5.py
```

This version adds:

- Race Radar tab
- Race Radar right-side/sidebar panel
- upcoming races ordered by time-to-start
- watched runner counts
- hotlist runner counts
- entry-candidate counts
- region mode shown as `PAPER_ELIGIBLE` or `RESEARCH_ONLY`

### 2. New behavioural watchlist engine

Installed as:

```text
Engines\behavioural_watchlist_v16_5.py
```

It reads recent `price_snapshots` from:

```text
betfair_trading_lab.db
```

and creates:

```text
Exports\behavioural_watchlist_v16_5.csv
Exports\race_radar_v16_5.csv
Exports\behavioural_watchlist_status_v16_5.json
```

This tracks behavioural continuity rather than one-off snapshot noise.

### 3. Settlement supervisor retained

Installed as:

```text
Engines\trade_settlement_supervisor_v16_4.py
```

This closes stale paper trades after races finish so the account does not fill up with undead OPEN trades, because apparently even fake bets need adult supervision.

### 4. API compliance retained

Installed as:

```text
Engines\api_compliance_guard_v14_7.py
```

The scanner remains protected by:

- single scanner lock
- minimum API gap
- no order/match projection in research market-book requests
- live-order safety lock

## Folder structure installed

```text
C:\Users\mikec\betfair-bot
│
├── betfair_edge_bot.py
├── strategy_config.json
├── Verify_v16_5.py
├── Launch_v16_5_Command_Centre.bat
├── Run_v16_5_Behavioural_Watchlist.bat
├── Run_v16_5_Settlement_Sweep.bat
│
├── Dashboards
│   └── executive_command_centre_v16_5.py
│
├── Engines
│   ├── behavioural_watchlist_v16_5.py
│   ├── hotlist_scanner_intelligence_v16_3.py
│   ├── trade_settlement_supervisor_v16_4.py
│   ├── api_compliance_guard_v14_7.py
│   ├── scanner_supervisor_v16_2.py
│   └── scanner_telemetry_v16_2_1.py
│
├── Exports
├── Logs
└── Backups
```

## Before installing

Close the Streamlit dashboard and stop the scanner if it is running.

From PowerShell:

```powershell
cd C:\Users\mikec\betfair-bot
.\Stop_Scanner_Supervisor_v16_2.bat
```

If that file is not present, use the dashboard Emergency Stop button first.

## How to install

1. Extract the zip file.
2. Open the extracted folder.
3. Double-click:

```text
Install_v16_5_Clean_Rebuild.bat
```

The installer backs up replaced files to:

```text
C:\Users\mikec\betfair-bot\Backups\pre_v16_5_...
```

Then it runs:

```text
Verify_v16_5.py
```

## How to launch

After install, double-click:

```text
Launch_v16_5_Command_Centre.bat
```

Then open the local Streamlit page shown in the terminal, normally:

```text
http://localhost:8580
```

## How to manually refresh Race Radar

Run:

```text
Run_v16_5_Behavioural_Watchlist.bat
```

The dashboard also refreshes this automatically when it loads.

## How to run paper trade settlement

Run:

```text
Run_v16_5_Settlement_Sweep.bat
```

This is paper-only. It does not touch Betfair orders.

## What to check after install

Open the dashboard and check:

1. Executive Summary shows scanner health.
2. Race Radar tab appears.
3. Race Radar sidebar appears.
4. Upcoming races are ordered by minutes-to-start.
5. UK/IE rows show `PAPER_ELIGIBLE`.
6. AUS and other non-UK/IE rows show `RESEARCH_ONLY`.
7. Settlement tab still opens.
8. Compliance tab still says live betting is OFF.

## Important limitation

v16.5 improves structure and visibility. It does not prove profitability.

The previous assessment showed the platform is close enough for better forward paper testing, but not ready for live staking. The highest-value next evidence will come from high-cadence hotlist snapshots and cleaner filtering of STOP_FIRST_NO_RELIEF style trades.

## Rollback

If something goes wrong, restore the files from the backup folder created during install:

```text
C:\Users\mikec\betfair-bot\Backups\pre_v16_5_...
```

Or copy back your previous dashboard:

```text
Dashboards\executive_command_centre_v16_1.py
```

## Files included in this zip

```text
Install_v16_5_Clean_Rebuild.bat
Launch_v16_5_Command_Centre.bat
Run_v16_5_Behavioural_Watchlist.bat
Run_v16_5_Settlement_Sweep.bat
Verify_v16_5.py
README_INSTALL_v16_5.md
betfair_edge_bot.py
strategy_config.json
Dashboards\executive_command_centre_v16_5.py
Engines\behavioural_watchlist_v16_5.py
Engines\hotlist_scanner_intelligence_v16_3.py
Engines\trade_settlement_supervisor_v16_4.py
Engines\api_compliance_guard_v14_7.py
Engines\scanner_supervisor_v16_2.py
Engines\scanner_telemetry_v16_2_1.py
```
