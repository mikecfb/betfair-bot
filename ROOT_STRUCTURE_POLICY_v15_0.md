# Root Structure Policy v15.0

This project is now protected by a structure guard.

## Root folder rule
Keep root for core entry points and backward-compatible launchers only.

## Where new files should go
- Engines: Python processing/research modules
- Dashboards: Streamlit dashboards
- Exports/Data: generated CSV/JSON outputs
- Reports: markdown/text reports
- Patches: downloadable or historical patch zip files
- Backups: backups and repair copies
- Logs: runtime logs
- Utils/Verification: verification and maintenance tools

## Safety rule
Do not manually move operational CSV/JSON outputs yet. Some dashboards still read legacy root paths. The guard creates plans first.
