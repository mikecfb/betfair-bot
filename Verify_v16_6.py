from __future__ import annotations
import json, py_compile
from pathlib import Path
ROOT = Path(__file__).resolve().parent
checks = [
    ROOT / "Engines" / "behavioural_edge_optimizer_v16_6.py",
    ROOT / "Dashboards" / "executive_command_centre_v16_5.py",
]
result = {"ok": True, "checked": [], "errors": []}
for path in checks:
    try:
        py_compile.compile(str(path), doraise=True)
        result["checked"].append(str(path))
    except Exception as exc:
        result["ok"] = False
        result["errors"].append(f"{path}: {exc}")
print(json.dumps(result, indent=2))
raise SystemExit(0 if result["ok"] else 1)
