from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
STATE_DIR = ROOT / "Core" / "State"
STATE_DIR.mkdir(parents=True, exist_ok=True)
LOG_DIR = ROOT / "Logs"
LOG_DIR.mkdir(exist_ok=True)
REGISTRY_PATH = STATE_DIR / "engine_process_registry_v16.json"
STATUS_PATH = ROOT / "Exports" / "engine_status_v16.json"
STATUS_PATH.parent.mkdir(exist_ok=True)

PYTHON = sys.executable


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _rel(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except Exception:
        return str(path)


def _script_exists(rel: str) -> bool:
    return (ROOT / rel).exists()


def _first_existing(paths: List[str]) -> Optional[str]:
    for p in paths:
        if (ROOT / p).exists():
            return p
    return None


def _streamlit_cmd(script: str, port: int) -> List[str]:
    return [PYTHON, "-m", "streamlit", "run", script, "--server.port", str(port), "--server.headless", "true"]


def _python_cmd(script: str) -> List[str]:
    return [PYTHON, script]


def engine_catalog() -> Dict[str, Dict]:
    unified_dash = _first_existing([
        "Dashboards/executive_command_centre_v16.py",
        "Dashboards/unified_research_dashboard_v14_8.py",
        "Dashboards/executive_intelligence_dashboard_v14_8_1.py",
        "Dashboards/platform_control_dashboard_v14_9.py",
    ]) or "Dashboards/executive_command_centre_v16.py"

    paper_dash = _first_existing([
        "Dashboards/paper_sessions_dashboard.py",
        "Dashboards/paper_trading_visibility_dashboard_v14_9.py",
    ]) or "Dashboards/paper_sessions_dashboard.py"

    regional_dash = _first_existing([
        "Dashboards/regional_collection_dashboard_v14_2.py",
    ]) or "Dashboards/regional_collection_dashboard_v14_2.py"

    return {
        "scanner": {
            "name": "Market Scanner Engine",
            "kind": "service",
            "description": "Live market scanning and snapshot collection. Research/paper only.",
            "command": _python_cmd("betfair_edge_bot.py"),
            "required_file": "betfair_edge_bot.py",
            "lock_file": ".betfair_scanner_v14_7.lock",
            "safe_to_stop": True,
        },
        "executive_dashboard": {
            "name": "Executive Command Centre",
            "kind": "service",
            "description": "Main v16 dashboard and operating interface.",
            "command": _streamlit_cmd(unified_dash, 8580),
            "required_file": unified_dash,
            "port": 8580,
            "safe_to_stop": True,
        },
        "paper_dashboard": {
            "name": "Paper Trading Monitor",
            "kind": "service",
            "description": "Open/closed paper-trade visibility.",
            "command": _streamlit_cmd(paper_dash, 8507),
            "required_file": paper_dash,
            "port": 8507,
            "safe_to_stop": True,
        },
        "regional_dashboard": {
            "name": "Regional Collection View",
            "kind": "service",
            "description": "AUS/regional near-miss collection view.",
            "command": _streamlit_cmd(regional_dash, 8520),
            "required_file": regional_dash,
            "port": 8520,
            "safe_to_stop": True,
        },
        "health_check": {
            "name": "Health Check",
            "kind": "task",
            "description": "Runs scanner/platform verification and writes reports.",
            "command": _python_cmd(_first_existing(["Verify_v15_0.py", "Verify_v14_7.py", "Verify_v14_9.py"]) or "Verify_v15_0.py"),
            "required_file": _first_existing(["Verify_v15_0.py", "Verify_v14_7.py", "Verify_v14_9.py"]) or "Verify_v15_0.py",
        },
        "trade_replay": {
            "name": "Trade Replay",
            "kind": "task",
            "description": "Rebuilds behavioural replay/archetype intelligence from saved data.",
            "command": _python_cmd(_first_existing(["Run_v14_3_Behavioural_Replay.bat", "Verify_v14_3.py"]) or "Verify_v14_3.py"),
            "required_file": _first_existing(["Run_v14_3_Behavioural_Replay.bat", "Verify_v14_3.py"]) or "Verify_v14_3.py",
            "shell": True,
        },
        "market_summary": {
            "name": "Market Summary Rebuild",
            "kind": "task",
            "description": "Regenerates executive summaries and latest intelligence outputs.",
            "command": _python_cmd(_first_existing(["Verify_v14_8_1.py", "Verify_v14_8.py", "Verify_v15_0.py"]) or "Verify_v14_8.py"),
            "required_file": _first_existing(["Verify_v14_8_1.py", "Verify_v14_8.py", "Verify_v15_0.py"]) or "Verify_v14_8.py",
        },
        "paper_visibility_rebuild": {
            "name": "Paper Trade Visibility Rebuild",
            "kind": "task",
            "description": "Rebuilds unified paper trade open/closed trade outputs.",
            "command": _python_cmd("Engines/paper_trade_monitor_v16.py"),
            "required_file": "Engines/paper_trade_monitor_v16.py",
        },
        "structure_guard": {
            "name": "Structure Guard",
            "kind": "task",
            "description": "Checks project structure and root cleanliness.",
            "command": _python_cmd(_first_existing(["Verify_v15_1.py", "Verify_v15_0.py"]) or "Verify_v15_0.py"),
            "required_file": _first_existing(["Verify_v15_1.py", "Verify_v15_0.py"]) or "Verify_v15_0.py",
        },
    }


def load_registry() -> Dict:
    if not REGISTRY_PATH.exists():
        return {"engines": {}}
    try:
        return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"engines": {}}


def save_registry(reg: Dict) -> None:
    reg["updated_utc"] = now_utc()
    REGISTRY_PATH.write_text(json.dumps(reg, indent=2), encoding="utf-8")


def is_pid_running(pid: int) -> bool:
    if not pid or pid <= 0:
        return False
    if os.name == "nt":
        try:
            out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True, timeout=5)
            return str(pid) in out.stdout
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except Exception:
        return False


def engine_status() -> Dict[str, Dict]:
    catalog = engine_catalog()
    reg = load_registry().get("engines", {})
    statuses = {}
    for key, meta in catalog.items():
        entry = reg.get(key, {})
        pid = int(entry.get("pid") or 0)
        running = is_pid_running(pid)
        required = meta.get("required_file")
        available = _script_exists(required) if required else True
        lock_file = meta.get("lock_file")
        lock_exists = (ROOT / lock_file).exists() if lock_file else False
        statuses[key] = {
            "key": key,
            "name": meta["name"],
            "kind": meta["kind"],
            "description": meta.get("description", ""),
            "running": bool(running),
            "available": bool(available),
            "pid": pid if running else None,
            "port": meta.get("port"),
            "started_utc": entry.get("started_utc") if running else None,
            "last_action_utc": entry.get("last_action_utc"),
            "last_action": entry.get("last_action"),
            "last_error": entry.get("last_error"),
            "lock_file": lock_file,
            "lock_exists": lock_exists,
            "status": "RUNNING" if running else ("LOCKED" if lock_exists and key == "scanner" else "STOPPED"),
        }
    STATUS_PATH.write_text(json.dumps({"generated_utc": now_utc(), "engines": statuses}, indent=2), encoding="utf-8")
    return statuses


def start_engine(key: str) -> Tuple[bool, str]:
    catalog = engine_catalog()
    if key not in catalog:
        return False, f"Unknown engine: {key}"
    meta = catalog[key]
    statuses = engine_status()
    if statuses.get(key, {}).get("running"):
        return True, f"{meta['name']} already running."
    required = meta.get("required_file")
    if required and not _script_exists(required):
        return False, f"Required file missing: {required}"

    cmd = meta["command"]
    shell = bool(meta.get("shell")) or (isinstance(cmd, list) and len(cmd) == 2 and str(cmd[1]).lower().endswith(".bat"))
    log_path = LOG_DIR / f"{key}_v16.log"
    try:
        log = open(log_path, "a", encoding="utf-8")
        log.write(f"\n--- START {now_utc()} ---\n")
        if shell:
            command_line = cmd[1] if isinstance(cmd, list) and len(cmd) > 1 and str(cmd[1]).lower().endswith(".bat") else " ".join(cmd)
            proc = subprocess.Popen(command_line, cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT, shell=True)
        else:
            proc = subprocess.Popen(cmd, cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT, shell=False)
        reg = load_registry()
        reg.setdefault("engines", {})[key] = {
            "pid": proc.pid,
            "started_utc": now_utc(),
            "last_action_utc": now_utc(),
            "last_action": "START",
            "last_error": None,
            "log": _rel(log_path),
        }
        save_registry(reg)
        return True, f"Started {meta['name']} (PID {proc.pid})."
    except Exception as exc:
        reg = load_registry()
        reg.setdefault("engines", {}).setdefault(key, {})
        reg["engines"][key].update({"last_action_utc": now_utc(), "last_action": "START_FAILED", "last_error": str(exc)})
        save_registry(reg)
        return False, f"Could not start {meta['name']}: {exc}"


def stop_engine(key: str) -> Tuple[bool, str]:
    catalog = engine_catalog()
    if key not in catalog:
        return False, f"Unknown engine: {key}"
    status = engine_status().get(key, {})
    pid = status.get("pid")
    name = catalog[key]["name"]
    if not pid:
        return True, f"{name} is not running."
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, text=True, timeout=15)
        else:
            os.kill(int(pid), signal.SIGTERM)
        reg = load_registry()
        reg.setdefault("engines", {}).setdefault(key, {})
        reg["engines"][key].update({"pid": None, "last_action_utc": now_utc(), "last_action": "STOP", "last_error": None})
        save_registry(reg)
        return True, f"Stopped {name}."
    except Exception as exc:
        return False, f"Could not stop {name}: {exc}"


def clear_stale_scanner_lock() -> Tuple[bool, str]:
    lock = ROOT / ".betfair_scanner_v14_7.lock"
    if not lock.exists():
        return True, "No scanner lock file exists."
    statuses = engine_status()
    if statuses.get("scanner", {}).get("running"):
        return False, "Scanner appears to be running. Refusing to delete active lock."
    try:
        lock.unlink()
        return True, "Deleted stale scanner lock."
    except Exception as exc:
        return False, f"Could not delete scanner lock: {exc}"


if __name__ == "__main__":
    print(json.dumps({"generated_utc": now_utc(), "engines": engine_status()}, indent=2))
