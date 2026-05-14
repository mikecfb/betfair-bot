# Betfair Research Platform v15.0 - Structure Foundation & Schema Stability

## Purpose
This patch tidies and protects the project structure without breaking existing launchers, dashboards or scanner paths.

It does **not** enable live betting.
It does **not** move core scanner files.
It does **not** move operational CSV/JSON outputs automatically.

## What it adds

- `Engines/schema_registry_v15_0.py`
  - Central schema alias/type/default handling.
  - Prevents fragile bridge/dashboard failures from slight CSV column drift.

- `Engines/project_structure_guard_v15_0.py`
  - Creates the recommended folder structure.
  - Produces a root structure audit.
  - Moves only low-risk files automatically: patch ZIPs and backup/pre-repair files.
  - Leaves CSV/JSON/MD outputs in place until all producers/readers are path-aware.

- repaired `Engines/paper_trade_visibility_bridge_v14_9.py`
  - Fixes the `str has no attribute astype` issue properly.
  - Uses the v15 schema registry when available.

- `Dashboards/structure_guard_dashboard_v15_0.py`
  - Shows structure health and what still needs manual review.

## Install
Extract into:

`C:\Users\mikec\betfair-bot`

Then run:

`Apply_v15_0_Structure_Foundation.bat`

Then run:

`Verify_v15_0.bat`

Optional dashboard:

`Launch_v15_0_Structure_Guard_Dashboard.bat`

Open:

`http://localhost:8600`

## Important safety decision
Generated CSV/JSON files are **not** automatically moved yet. Some dashboards and engines still expect legacy root paths. Moving them now would be an excellent way to summon bugs, and apparently we have enough of those already.

## Future rule
New files should conform to:

- Engines → Python engines
- Dashboards → Streamlit dashboards
- Exports/Data → generated outputs
- Reports → reports and markdown findings
- Logs → runtime logs
- Patches → patch zip files
- Backups → backups and repair copies
- Utils/Verification → verification tools
