# Betfair Architecture Cleanup v19.1

## Purpose

This phase adds safe tooling to understand and tidy the Betfair research platform without breaking active runtime behaviour.

It is deliberately conservative because the project now contains multiple generations of launchers, verifiers, patch packages and research scripts. The goal is to reduce confusion without touching the live research machinery.

## What this package adds

```text
Tools/architecture_cleanup_manifest_v19_1.py
Tools/dry_run_architecture_cleanup_v19_1.py
Tools/apply_architecture_cleanup_v19_1.py
Verify_Architecture_Cleanup_v19_1.py
START_HERE/README_START_HERE_v19_1.md
START_HERE/Start_Research_Platform_SAFE_v19_1.bat
Docs/README_ARCHITECTURE_CLEANUP_v19_1.md
MANIFEST_RUNTIME_v19_1_INITIAL.json
TEST_RESULTS_ARCHITECTURE_CLEANUP_v19_1.txt
```

## Safety rules

The tools are designed to avoid:

- deleting files
- modifying scanner logic
- modifying cadence logic
- modifying execution logic
- modifying `strategy_config.json`
- modifying database schema or database contents
- changing paper trader behaviour
- adding live betting capability
- touching `.env`, DB files, exports, config folders or data folders

## Step 1 - Verify package

```powershell
python Verify_Architecture_Cleanup_v19_1.py
```

Expected result:

```text
Verification PASS
```

## Step 2 - Generate dry-run report

```powershell
python Tools\dry_run_architecture_cleanup_v19_1.py
```

Outputs:

```text
Exports/ArchitectureCleanup_v19_1/runtime_manifest_v19_1.json
Exports/ArchitectureCleanup_v19_1/runtime_manifest_v19_1.csv
Exports/ArchitectureCleanup_v19_1/architecture_cleanup_dry_run_report_v19_1.md
```

No files are moved.

## Step 3 - Review archive candidates

Open:

```text
Exports/ArchitectureCleanup_v19_1/runtime_manifest_v19_1.csv
```

Review rows where:

```text
category = archive_candidate
```

These are usually old zip packages, old v14-v18 patch files, old apply scripts, old repair launchers and obsolete test-result files.

## Step 4 - Optional staged apply

Use a small limit first:

```powershell
python Tools\apply_architecture_cleanup_v19_1.py --limit 20 --apply
```

This only moves eligible archive candidates into:

```text
Archive/ArchitectureCleanup_v19_1/
```

No files are deleted.

## Rollback

Because files are only moved, rollback is manual but simple:

1. Open the apply log:

```text
Exports/ArchitectureCleanup_v19_1/architecture_cleanup_apply_log_v19_1.txt
```

2. Move each archived file back to its original path.

3. Re-run:

```powershell
python Verify_Architecture_Cleanup_v19_1.py
python Tools\dry_run_architecture_cleanup_v19_1.py
```

## Recommended use

Treat this as an audit and quarantine phase, not a deletion phase. Once the project has run cleanly for several days with the root folder simplified, you can decide separately whether old archive artefacts should be backed up outside the project.
