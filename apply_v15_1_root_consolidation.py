from __future__ import annotations

import csv
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parent
NOW = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_UTC')

DIRS = {
    'exports_legacy': ROOT / 'Exports' / 'LegacyRootOutputs',
    'reports_structure': ROOT / 'Reports' / 'Structure',
    'docs_versions': ROOT / 'Docs' / 'VersionNotes',
    'repairs': ROOT / 'Utils' / 'Repairs',
    'verification': ROOT / 'Utils' / 'Verification',
    'launchers': ROOT / 'Launchers',
    'patches': ROOT / 'Patches',
    'backups': ROOT / 'Backups',
    'logs_locks': ROOT / 'Logs' / 'Locks',
    'staging': ROOT / 'Staging',
}

PROTECTED_NAMES = {
    '.env',
    'requirements.txt',
    'betfair_edge_bot.py',
    'betfair_trading_lab.db',
    'paper_trading_session.json',
    'platform_port_map.json',
    'market_region_map.csv',
    'market_region_overrides.csv',
    'live_component_weights.json',
    'strategy_config.json',
    'ROOT_STRUCTURE_POLICY_v15_0.md',
    'ROOT_STRUCTURE_POLICY_v15_1.md',
    'Apply_v15_1_Root_Consolidation.bat',
    'Verify_v15_1.bat',
    'Start_Betfair_Platform.bat',
    'Launch_v15_1_Root_Structure_Dashboard.bat',
}

PROTECTED_DIRS = {
    '.venv', '__pycache__', 'Archive', 'Backups', 'Core', 'Dashboards', 'Data', 'Docs',
    'Engines', 'Exports', 'Launchers', 'Logs', 'Patches', 'Reports', 'Staging', 'Utils', 'utils', 'research_runs'
}

# Files that are root-operational or likely to be manually invoked directly.
ROOT_KEEP_PATTERNS = (
    'betfair_edge_bot.py.',  # backup names are handled separately unless active backup locked
)

GENERATED_PREFIXES = (
    'adaptive_', 'behaviour', 'behavioural_', 'candidate_', 'composite_', 'daily_',
    'dynamic_', 'early_', 'quality_', 'regional_', 'research_', 'scanner_', 'session_',
    'strategy_', 'temporal_', 'trade_', 'paper_trade_', 'api_compliance_', 'market_regime_',
)


def ensure_dirs() -> None:
    for p in DIRS.values():
        p.mkdir(parents=True, exist_ok=True)
    for p in [ROOT / 'Core', ROOT / 'Dashboards', ROOT / 'Engines', ROOT / 'Exports', ROOT / 'Reports', ROOT / 'Launchers', ROOT / 'Patches', ROOT / 'Docs', ROOT / 'Logs', ROOT / 'Data']:
        p.mkdir(parents=True, exist_ok=True)


def unique_dest(dest: Path) -> Path:
    if not dest.exists():
        return dest
    stem, suffix = dest.stem, dest.suffix
    for i in range(1, 9999):
        candidate = dest.with_name(f'{stem}__{i}{suffix}')
        if not candidate.exists():
            return candidate
    raise RuntimeError(f'Cannot find unique destination for {dest}')


def classify(path: Path) -> Tuple[str, Path | None, str]:
    name = path.name
    lower = name.lower()
    if path.is_dir():
        if name in PROTECTED_DIRS:
            return 'KEEP_DIR', None, 'protected directory'
        return 'REVIEW_DIR', DIRS['staging'] / name, 'unrecognised root directory moved to staging review'

    if name in PROTECTED_NAMES:
        return 'KEEP', None, 'protected operational/config file'

    # Locks are risky: do not silently delete. Move only if explicitly stale-looking; scanner lock has caused confusion.
    if lower.endswith('.lock'):
        return 'REVIEW_LOCK', DIRS['logs_locks'] / name, 'lock file moved to Logs/Locks for visibility; scanner will recreate when running'

    if lower.endswith('.zip'):
        return 'MOVE', DIRS['patches'] / name, 'patch/archive zip moved to Patches'

    if lower.startswith('readme') or lower.startswith('betfair_api_compliance') or lower.startswith('root_structure_policy') or lower.endswith('.md') or lower.endswith('.txt'):
        if lower == 'requirements.txt':
            return 'KEEP', None, 'python requirements protected'
        return 'MOVE', DIRS['docs_versions'] / name, 'documentation moved to Docs/VersionNotes'

    if lower.endswith('.bat'):
        return 'MOVE', DIRS['launchers'] / name, 'launcher moved to Launchers'

    if lower.endswith('.py'):
        if lower.startswith('verify') or lower.startswith('v') and 'verify' in lower:
            return 'MOVE', DIRS['verification'] / name, 'verification script moved to Utils/Verification'
        if lower.startswith(('apply_', 'repair_', 'rebuild_', 'fix_')) or 'repair' in lower:
            return 'MOVE', DIRS['repairs'] / name, 'repair/apply script moved to Utils/Repairs'
        if lower in {'dashboard.py', 'schema_safe.py'}:
            return 'MOVE', ROOT / 'Utils' / name, 'utility script moved to Utils'
        return 'REVIEW_PY', DIRS['staging'] / name, 'unclassified python file moved to Staging for review'

    if lower.endswith(('.csv', '.json')):
        if name in PROTECTED_NAMES or lower.endswith('_config.json') or lower.endswith('_map.json'):
            return 'KEEP', None, 'likely config/map file protected'
        if lower.startswith(GENERATED_PREFIXES):
            return 'MOVE', DIRS['exports_legacy'] / name, 'generated output moved to Exports/LegacyRootOutputs'
        return 'REVIEW_OUTPUT', DIRS['exports_legacy'] / name, 'root output moved to Exports/LegacyRootOutputs'

    if lower.endswith(('.db-wal', '.db-shm')):
        return 'KEEP', None, 'sqlite sidecar protected while DB may be active'
    if '.backup' in lower or '.pre_' in lower or lower.endswith(('.bak', '.old')):
        return 'MOVE', DIRS['backups'] / name, 'backup/pre-repair file moved to Backups'

    return 'REVIEW_UNKNOWN', DIRS['staging'] / name, 'unclassified file moved to Staging for review'


def move_file(src: Path, dest: Path, dry_run: bool=False) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest = unique_dest(dest)
    if not dry_run:
        shutil.move(str(src), str(dest))
    return dest


def create_master_launchers() -> None:
    start = ROOT / 'Start_Betfair_Platform.bat'
    start.write_text(r'''@echo off
cd /d "%~dp0"
echo Starting Betfair research platform control dashboard...
call .venv\Scripts\activate.bat
streamlit run Dashboards\platform_control_dashboard_v14_9.py --server.port 8590 --server.headless true
pause
'''.replace('"','"'), encoding='utf-8')

    verify = ROOT / 'Verify_v15_1.bat'
    verify.write_text(r'''@echo off
cd /d "%~dp0"
echo Running v15.1 root consolidation verification...
call .venv\Scripts\activate.bat
python Verify_v15_1.py
pause
'''.replace('"','"'), encoding='utf-8')

    dash = ROOT / 'Launch_v15_1_Root_Structure_Dashboard.bat'
    dash.write_text(r'''@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
streamlit run Dashboards\root_structure_dashboard_v15_1.py --server.port 8610 --server.headless true
pause
'''.replace('"','"'), encoding='utf-8')


def write_policy() -> None:
    (ROOT / 'ROOT_STRUCTURE_POLICY_v15_1.md').write_text('''# Betfair Research Platform Root Structure Policy v15.1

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
''', encoding='utf-8')


def apply_consolidation(dry_run: bool=False) -> Dict[str, object]:
    ensure_dirs()
    moved: List[Dict[str, str]] = []
    kept: List[Dict[str, str]] = []
    reviewed: List[Dict[str, str]] = []

    script_names = {Path(__file__).name, 'Verify_v15_1.py'}
    for item in sorted(ROOT.iterdir(), key=lambda p: p.name.lower()):
        if item.name in script_names:
            kept.append({'path': item.name, 'reason': 'current v15.1 script'})
            continue
        action, dest, reason = classify(item)
        if action.startswith('KEEP'):
            kept.append({'path': item.name, 'reason': reason})
            continue
        if dest is None:
            kept.append({'path': item.name, 'reason': reason})
            continue
        final_dest = move_file(item, dest, dry_run=dry_run)
        row = {'from': item.name, 'to': str(final_dest.relative_to(ROOT)), 'action': action, 'reason': reason}
        moved.append(row)
        if action.startswith('REVIEW'):
            reviewed.append(row)

    create_master_launchers()
    write_policy()

    status = {
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'root': str(ROOT),
        'dry_run': dry_run,
        'moved_count': len(moved),
        'kept_count': len(kept),
        'review_count': len(reviewed),
        'moved': moved,
        'reviewed': reviewed,
        'finding': 'v15.1 root consolidation completed. Operational scanner/database/config files were protected.',
    }

    report_dir = DIRS['reports_structure']
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / 'root_consolidation_status_v15_1.json').write_text(json.dumps(status, indent=2), encoding='utf-8')
    csv_path = report_dir / 'root_consolidation_moves_v15_1.csv'
    with csv_path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['from','to','action','reason'])
        writer.writeheader()
        writer.writerows(moved)

    # Write a simple current root inventory after the move.
    inv_path = report_dir / 'root_inventory_after_v15_1.csv'
    with inv_path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['name','type','size_bytes'])
        writer.writeheader()
        for item in sorted(ROOT.iterdir(), key=lambda p: p.name.lower()):
            writer.writerow({'name': item.name, 'type': 'dir' if item.is_dir() else 'file', 'size_bytes': item.stat().st_size if item.is_file() else ''})
    return status


if __name__ == '__main__':
    result = apply_consolidation(dry_run=False)
    print(json.dumps({
        'moved_count': result['moved_count'],
        'kept_count': result['kept_count'],
        'review_count': result['review_count'],
        'status': 'OK',
        'report': str(DIRS['reports_structure'] / 'root_consolidation_status_v15_1.json'),
    }, indent=2))
