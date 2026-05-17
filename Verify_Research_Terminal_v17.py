
from pathlib import Path
import ast, sys
ROOT=Path(__file__).resolve().parent
files=[
ROOT/"Dashboards/ResearchTerminal_v17/research_terminal_v17.py",
ROOT/"Dashboards/ResearchTerminal_v17/research_terminal_data_v17.py",
ROOT/"Launchers/Start_Research_Terminal_v17.bat",
ROOT/"README_RESEARCH_TERMINAL_v17.md",
]
missing=[str(p) for p in files if not p.exists()]
if missing:
    print("Verification FAIL missing files:", missing); sys.exit(1)
for p in files[:2]:
    ast.parse(p.read_text(encoding="utf-8"))
    txt=p.read_text(encoding="utf-8").lower()
    banned=["placeorders","cancelorders","replaceorders","updateorders","login_client(","listmarketbook(","betting.betting"]
    found=[b for b in banned if b in txt]
    if found:
        print("Verification FAIL API/order strings found", p, found); sys.exit(1)
print("Verification PASS: Research Terminal v17 files present, syntax valid, and no API/order placement calls detected.")
