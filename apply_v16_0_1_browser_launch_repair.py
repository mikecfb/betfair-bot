from __future__ import annotations

from pathlib import Path
import re
import py_compile

ROOT = Path(__file__).resolve().parent
if not (ROOT / 'betfair_edge_bot.py').exists() and (ROOT.parent / 'betfair_edge_bot.py').exists():
    ROOT = ROOT.parent

print('v16.0.1 browser launch repair starting...')
print(f'Project root: {ROOT}')

TARGET_PORTS = {
    'Launch_v16_0_Executive_Command_Centre.bat': 8620,
    'Launch_v15_1_Root_Structure_Dashboard.bat': 8610,
    'Launch_v15_0_Structure_Guard_Dashboard.bat': 8600,
    'Launch_v14_8_Unified_Research_Dashboard.bat': 8580,
    'Launch_v14_9_Platform_Control.bat': 8590,
    'Launch_v14_9_Paper_Trading_Visibility.bat': 8507,
}

# Search root and Launchers folder for launchers.
search_dirs = [ROOT, ROOT / 'Launchers']
changed = []
missing = []

def detect_port(text: str, default: int | None = None) -> int | None:
    m = re.search(r'--server\.port\s+(\d+)', text)
    if m:
        return int(m.group(1))
    m = re.search(r'localhost:(\d+)', text)
    if m:
        return int(m.group(1))
    return default


def ensure_browser_open(path: Path, port: int) -> bool:
    text = path.read_text(encoding='utf-8', errors='ignore')
    if f'http://localhost:{port}' in text and 'start ""' in text.lower():
        return False
    backup = path.with_suffix(path.suffix + '.pre_v16_0_1_browser_repair')
    if not backup.exists():
        backup.write_text(text, encoding='utf-8')

    lines = text.splitlines()
    new_lines = []
    inserted = False
    for line in lines:
        stripped = line.strip().lower()
        # Insert just before streamlit run. START opens dashboard while current CMD keeps server alive.
        if (not inserted) and ('streamlit run' in stripped):
            new_lines.extend([
                f'echo Opening dashboard at http://localhost:{port} ...',
                'timeout /t 2 /nobreak >nul',
                f'start "" "http://localhost:{port}"',
            ])
            inserted = True
        new_lines.append(line)

    if not inserted:
        # Fallback: append opening line at top-ish, but do not break launchers that call another bat.
        new_lines.extend([
            '',
            f'echo If the browser did not open automatically, use: http://localhost:{port}',
            f'start "" "http://localhost:{port}"',
        ])

    path.write_text('\n'.join(new_lines) + '\n', encoding='utf-8')
    return True

for name, default_port in TARGET_PORTS.items():
    found = False
    for d in search_dirs:
        p = d / name
        if p.exists():
            found = True
            port = detect_port(p.read_text(encoding='utf-8', errors='ignore'), default_port) or default_port
            if ensure_browser_open(p, port):
                changed.append(str(p.relative_to(ROOT)))
    if not found:
        missing.append(name)

# Also add one very simple reliable launcher in root for the command centre.
main_launcher = ROOT / 'Start_Command_Centre.bat'
main_launcher.write_text(r'''@echo off
cd /d "%~dp0"
echo Starting Betfair Executive Command Centre v16 on http://localhost:8620
start "" "http://localhost:8620"
call .venv\Scripts\activate.bat
streamlit run Dashboards\executive_command_centre_v16_0.py --server.port 8620 --server.headless true
pause
'''.replace('\\', '\\'), encoding='utf-8')
changed.append(main_launcher.name)

# Create a tiny verification helper.
verify = ROOT / 'Verify_v16_0_1.bat'
verify.write_text(r'''@echo off
cd /d "%~dp0"
echo Checking v16.0.1 browser launch repair...
if exist Dashboards\executive_command_centre_v16_0.py (
  echo OK dashboard file found.
) else (
  echo MISSING Dashboards\executive_command_centre_v16_0.py
)
if exist Start_Command_Centre.bat (
  echo OK Start_Command_Centre.bat found.
) else (
  echo MISSING Start_Command_Centre.bat
)
echo Launch with: Start_Command_Centre.bat
echo If browser does not open, manually use http://localhost:8620
pause
'''.replace('\\', '\\'), encoding='utf-8')
changed.append(verify.name)

print('Updated launchers:')
for c in changed:
    print(' -', c)
if missing:
    print('Launchers not found, skipped:')
    for m in missing:
        print(' -', m)
print('v16.0.1 browser launch repair complete.')
