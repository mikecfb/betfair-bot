# START HERE - Betfair Research Platform v19.1

This folder is a safe entry point for the project.

## Safe defaults

- Research-only.
- No live betting.
- No Betfair order execution.
- No database mutation.
- No strategy config mutation.
- No scanner/cadence/execution mutation.

## Recommended daily use

From project root:

```powershell
python Verify_Architecture_Cleanup_v19_1.py
python Tools\dry_run_architecture_cleanup_v19_1.py
```

To open the portfolio intelligence dashboard, if installed:

```powershell
python run_portfolio_intelligence_centre_v19_1.py
```

## Cleanup use

The cleanup system is designed as two stages:

1. Dry-run report only.
2. Optional archive move after manual review.

Do **not** run apply mode until you have reviewed:

```text
Exports/ArchitectureCleanup_v19_1/runtime_manifest_v19_1.csv
Exports/ArchitectureCleanup_v19_1/architecture_cleanup_dry_run_report_v19_1.md
```

Optional staged apply, after review:

```powershell
python Tools\apply_architecture_cleanup_v19_1.py --limit 20 --apply
```

This moves eligible legacy package/patch artefacts into:

```text
Archive/ArchitectureCleanup_v19_1/
```

It does not delete anything.
