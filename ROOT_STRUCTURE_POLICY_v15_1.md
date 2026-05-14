# Betfair Research Platform Root Structure Policy v15.1

The project root should contain only:

- core folders
- `betfair_edge_bot.py`
- `betfair_trading_lab.db`
- essential config files
- the current master launch/verify scripts

Generated research outputs should go under `Exports/` or `Reports/`.
Patch zip files should go under `Patches/`.
Launchers should go under `Launchers/`.
Repair/apply scripts should go under `Utils/Repairs/`.
Verification scripts should go under `Utils/Verification/`.

v15.1 keeps operational files in place and moves only files that are low-risk or obviously generated clutter. Future upgrades should use `Core/path_registry_v15_1.py` and avoid writing new CSV/JSON reports directly into the root.
