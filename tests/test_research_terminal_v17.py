from pathlib import Path
import ast
ROOT=Path(__file__).resolve().parents[1]
for rel in ["Dashboards/ResearchTerminal_v17/research_terminal_v17.py","Dashboards/ResearchTerminal_v17/research_terminal_data_v17.py"]:
    ast.parse((ROOT/rel).read_text(encoding="utf-8"))
print("TEST PASS")
