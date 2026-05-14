from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parent.parent
EXPORTS = ROOT / "Exports"
EXPORTS.mkdir(exist_ok=True)
STATUS_OUT = EXPORTS / "platform_orchestrator_status_v14_9.json"

COMPONENTS = {
    "scanner": {
        "description": "Main Betfair scanner. Collects price snapshots and opens scanner-driven paper trades if candidates survive gates.",
        "command": "start \"Betfair Scanner v14.9\" cmd /k \"cd /d {root} && .venv\\Scripts\\activate && python betfair_edge_bot.py\"",
        "port": None,
        "key_file": ROOT / "betfair_edge_bot.py",
    },
    "executive_dashboard": {
        "description": "Unified executive dashboard.",
        "command": "start \"Betfair Executive Dashboard 8580\" cmd /k \"cd /d {root} && .venv\\Scripts\\activate && streamlit run Dashboards\\executive_intelligence_dashboard_v14_8_1.py --server.port 8580 --server.headless true\"",
        "port": 8580,
        "key_file": ROOT / "Dashboards" / "executive_intelligence_dashboard_v14_8_1.py",
    },
    "paper_sessions_dashboard": {
        "description": "Paper trading visibility dashboard.",
        "command": "start \"Paper Sessions 8507\" cmd /k \"cd /d {root} && .venv\\Scripts\\activate && streamlit run Dashboards\\paper_sessions_dashboard.py --server.port 8507 --server.headless true\"",
        "port": 8507,
        "key_file": ROOT / "Dashboards" / "paper_sessions_dashboard.py",
    },
}


def port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=0.25):
            return True
    except OSError:
        return False


def component_status() -> Dict[str, Dict[str, object]]:
    out = {}
    for name, meta in COMPONENTS.items():
        port = meta.get("port")
        key_file = Path(meta["key_file"])
        out[name] = {
            "description": meta["description"],
            "key_file_exists": key_file.exists(),
            "port": port,
            "port_open": port_open(port) if port else None,
            "launch_command_available": True,
        }
    return out


def write_status() -> Dict[str, object]:
    status = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "root": str(ROOT),
        "components": component_status(),
        "guidance": "Use Launch_v14_9_Platform_Control.bat for the control dashboard. Scanner still needs explicit start from the control dashboard or scanner launcher; the dashboard cannot collect data by itself.",
    }
    STATUS_OUT.write_text(json.dumps(status, indent=2), encoding="utf-8")
    return status


def launch_component(name: str) -> str:
    if name not in COMPONENTS:
        return f"Unknown component: {name}"
    cmd = COMPONENTS[name]["command"].format(root=str(ROOT))
    if os.name == "nt":
        subprocess.Popen(cmd, shell=True, cwd=str(ROOT))
    else:
        return "Launch is only automated on Windows. Run the command manually in this environment."
    return f"Launch requested for {name}"


def rebuild_research_outputs() -> List[str]:
    messages = []
    bridge = ROOT / "Engines" / "paper_trade_visibility_bridge_v14_9.py"
    if bridge.exists():
        result = subprocess.run([sys.executable, str(bridge)], cwd=str(ROOT), capture_output=True, text=True)
        messages.append(result.stdout.strip() or result.stderr.strip() or "Paper visibility rebuild completed.")
    else:
        messages.append("Paper visibility bridge not found.")
    write_status()
    return messages


if __name__ == "__main__":
    print(json.dumps(write_status(), indent=2))
