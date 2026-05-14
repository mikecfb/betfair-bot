from __future__ import annotations

import json
import py_compile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REQUIRED_DIRS = [
    'Archive','Backups','Core','Dashboards','Data','Docs','Engines','Exports','Launchers','Logs','Patches','Reports','Staging','Utils'
]
REQUIRED_FILES = [
    'betfair_edge_bot.py',
    'betfair_trading_lab.db',
    'ROOT_STRUCTURE_POLICY_v15_1.md',
    'Start_Betfair_Platform.bat',
]
PY_FILES = [
    ROOT / 'apply_v15_1_root_consolidation.py',
    ROOT / 'Verify_v15_1.py',
    ROOT / 'Core' / 'path_registry_v15_1.py',
    ROOT / 'Engines' / 'root_structure_guard_v15_1.py',
    ROOT / 'Dashboards' / 'root_structure_dashboard_v15_1.py',
]

ALLOWED_ROOT_SUFFIXES = {'.py', '.bat', '.md', '.txt', '.db', '.json', '.csv', '.env'}


def main() -> None:
    print('v15.1 verification starting...')
    for p in PY_FILES:
        if p.exists():
            py_compile.compile(str(p), doraise=True)
            print('OK syntax:', p.relative_to(ROOT))
        else:
            raise SystemExit(f'Missing required python file: {p}')

    missing_dirs = [d for d in REQUIRED_DIRS if not (ROOT / d).exists()]
    if missing_dirs:
        raise SystemExit('Missing required folders: ' + ', '.join(missing_dirs))
    print('OK required folders present')

    missing_files = [f for f in REQUIRED_FILES if not (ROOT / f).exists()]
    if missing_files:
        raise SystemExit('Missing protected root files: ' + ', '.join(missing_files))
    print('OK protected operational files present')

    status_path = ROOT / 'Reports' / 'Structure' / 'root_consolidation_status_v15_1.json'
    if not status_path.exists():
        raise SystemExit('Missing consolidation status report. Run Apply_v15_1_Root_Consolidation.bat first.')
    status = json.loads(status_path.read_text(encoding='utf-8'))
    print('Moved files:', status.get('moved_count'))
    print('Review files:', status.get('review_count'))

    root_files = [p.name for p in ROOT.iterdir() if p.is_file()]
    clutter = [f for f in root_files if f.lower().endswith(('.zip',))]
    if clutter:
        raise SystemExit('Patch zips still found in root: ' + ', '.join(clutter[:10]))

    csv_json_clutter = [f for f in root_files if f.lower().endswith(('.csv','.json')) and f not in {'paper_trading_session.json','platform_port_map.json','live_component_weights.json','market_region_map.csv','market_region_overrides.csv','strategy_config.json'}]
    print('Remaining non-config CSV/JSON root files:', len(csv_json_clutter))
    if len(csv_json_clutter) > 10:
        raise SystemExit('Too many generated CSV/JSON files remain in root. Consolidation may not have run fully.')

    print('v15.1 verification complete. Root consolidation and future-structure protection are ready.')

if __name__ == '__main__':
    main()
