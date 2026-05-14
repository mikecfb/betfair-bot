from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parent.parent
REPORT_DIR = ROOT / 'Reports' / 'Structure'
REPORT_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_ROOT_FILES = {
    '.env', 'requirements.txt', 'betfair_edge_bot.py', 'betfair_trading_lab.db',
    'paper_trading_session.json', 'platform_port_map.json', 'market_region_map.csv',
    'market_region_overrides.csv', 'live_component_weights.json', 'strategy_config.json',
    'ROOT_STRUCTURE_POLICY_v15_1.md', 'Apply_v15_1_Root_Consolidation.bat',
    'Verify_v15_1.bat', 'Verify_v15_1.py', 'apply_v15_1_root_consolidation.py',
    'Start_Betfair_Platform.bat', 'Launch_v15_1_Root_Structure_Dashboard.bat'
}
ALLOWED_ROOT_DIRS = {
    '.venv', '__pycache__', 'Archive', 'Backups', 'Core', 'Dashboards', 'Data', 'Docs',
    'Engines', 'Exports', 'Launchers', 'Logs', 'Patches', 'Reports', 'Staging', 'Utils', 'utils', 'research_runs'
}


def audit_root() -> Dict[str, object]:
    rows: List[Dict[str, str]] = []
    for item in sorted(ROOT.iterdir(), key=lambda p: p.name.lower()):
        if item.is_dir():
            status = 'OK' if item.name in ALLOWED_ROOT_DIRS else 'REVIEW_DIR'
            category = 'directory'
        else:
            status = 'OK' if item.name in ALLOWED_ROOT_FILES else 'REVIEW_FILE'
            category = 'file'
            if item.name.lower().endswith(('.csv','.json','.zip')) and item.name not in ALLOWED_ROOT_FILES:
                status = 'MOVE_RECOMMENDED'
        rows.append({
            'name': item.name,
            'type': category,
            'status': status,
            'size_bytes': str(item.stat().st_size if item.is_file() else ''),
        })
    csv_path = REPORT_DIR / 'root_structure_audit_v15_1.csv'
    with csv_path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['name','type','status','size_bytes'])
        writer.writeheader()
        writer.writerows(rows)
    summary = {
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'root': str(ROOT),
        'items': len(rows),
        'ok': sum(1 for r in rows if r['status'] == 'OK'),
        'move_recommended': sum(1 for r in rows if r['status'] == 'MOVE_RECOMMENDED'),
        'review': sum(1 for r in rows if r['status'].startswith('REVIEW')),
        'audit_csv': str(csv_path),
        'finding': 'Root should now contain only core operational files and folders. Use Apply_v15_1_Root_Consolidation.bat to clean future clutter.',
    }
    (REPORT_DIR / 'root_structure_status_v15_1.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    return summary

if __name__ == '__main__':
    print(json.dumps(audit_root(), indent=2))
