from pathlib import Path
import ast, json, subprocess, sys
required = ['api_acquisition_v19/__init__.py','api_acquisition_v19/acquisition_planner.py','api_acquisition_v19/session_recovery_guard.py','run_api_acquisition_v19.py','dashboard_acquisition_panel_v19.py','README_API_ACQUISITION_v19.md','Docs/API_ACQUISITION_v19_ARCHITECTURE.md']
for rel in required:
    if not Path(rel).exists(): raise SystemExit(f'Verification FAIL: missing {rel}')
for rel in required:
    if rel.endswith('.py'): ast.parse(Path(rel).read_text(encoding='utf-8'))
text='\n'.join(Path(rel).read_text(encoding='utf-8', errors='ignore') for rel in required if rel.endswith('.py'))
for forbidden in ['placeOrders','cancelOrders','replaceOrders','listMarketBook(','listMarketCatalogue(','APIClient','send_order']:
    if forbidden in text: raise SystemExit(f'Verification FAIL: forbidden live/API pattern found: {forbidden}')
subprocess.run([sys.executable,'run_api_acquisition_v19.py'], check=True)
for rel in ['Exports/Acquisition_v19/api_acquisition_report_v19.json','Exports/Acquisition_v19/adaptive_market_acquisition_plan_v19.csv','Exports/Acquisition_v19/replay_integrity_report_v19.json','Exports/Acquisition_v19/session_recovery_design_v19.json','Exports/Acquisition_v19/dashboard_acquisition_summary_v19.csv']:
    if not Path(rel).exists(): raise SystemExit(f'Verification FAIL: output missing {rel}')
report=json.loads(Path('Exports/Acquisition_v19/api_acquisition_report_v19.json').read_text(encoding='utf-8'))
if not report.get('safety',{}).get('research_only'): raise SystemExit('Verification FAIL: report is not marked research-only')
print('Verification PASS: v19 acquisition framework generated outputs and contains no API/order-placement calls.')
