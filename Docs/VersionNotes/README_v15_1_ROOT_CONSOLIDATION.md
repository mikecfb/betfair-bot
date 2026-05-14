# v15.1 Root Consolidation & Compatibility Guard

## Purpose
v15.1 cleans the root folder without moving core operational files such as:

- `betfair_edge_bot.py`
- `betfair_trading_lab.db`
- `.env`
- core config/map files
- dashboard and engine folders

It moves clutter into controlled folders:

- patch ZIPs -> `Patches/`
- launchers -> `Launchers/`
- generated CSV/JSON outputs -> `Exports/LegacyRootOutputs/`
- repair scripts -> `Utils/Repairs/`
- verification scripts -> `Utils/Verification/`
- version notes -> `Docs/VersionNotes/`
- unknown files -> `Staging/`

## Install
Extract into:

`C:\Users\mikec\betfair-bot`

Then run:

`Apply_v15_1_Root_Consolidation.bat`

Then run:

`Verify_v15_1.bat`

Optional dashboard:

`Launch_v15_1_Root_Structure_Dashboard.bat`

Open:

`http://localhost:8610`

## Important
Do not manually move files. The script protects scanner, database and config files. Future generated files should use `Core/path_registry_v15_1.py` so the root does not become a spreadsheet swamp again.
