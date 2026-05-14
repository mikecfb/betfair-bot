from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parent.parent
EXPORTS = ROOT / "Exports"
LOGS = ROOT / "Logs"
STATE_DIR = ROOT / "Core" / "State"
for p in (EXPORTS, LOGS, STATE_DIR):
    p.mkdir(parents=True, exist_ok=True)

STATE_PATH = STATE_DIR / "scanner_supervisor_state_v16_2.json"
LOG_PATH = LOGS / "scanner_supervisor_v16_2.log"
LOCK_PATH = ROOT / ".betfair_scanner_v14_7.lock"
SCANNER_PATH = ROOT / "betfair_edge_bot.py"
PYTHON_EXE = ROOT / ".venv" / "Scripts" / "python.exe"

DEFAULT_STATE: Dict[str, Any] = {
    "enabled": True,
    "autostart": True,
    "restart_on_crash": True,
    "last_check_utc": None,
    "last_start_utc": None,
    "last_stop_utc": None,
    "last_error": "",
    "pid": None,
    "status": "UNKNOWN",
    "scanner_path": str(SCANNER_PATH),
    "lock_path": str(LOCK_PATH),
    "safety": {
        "live_betting": "OFF",
        "aus_paper_trading": "OFF_UNLESS_EXPLICITLY_ENABLED_ELSEWHERE",
        "order_placement": "DISABLED_BY_DESIGN",
    },
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def log(message: str) -> None:
    line = f"{utc_now()} | {message}\n"
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(line)


def read_state() -> Dict[str, Any]:
    if not STATE_PATH.exists():
        return dict(DEFAULT_STATE)
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        merged = dict(DEFAULT_STATE)
        merged.update(data)
        return merged
    except Exception as exc:
        log(f"STATE_READ_ERROR {exc}")
        return dict(DEFAULT_STATE)


def write_state(state: Dict[str, Any]) -> None:
    state = dict(state)
    state["last_check_utc"] = utc_now()
    STATE_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


def pid_running(pid: Optional[int]) -> bool:
    if not pid:
        return False
    try:
        os.kill(int(pid), 0)
        return True
    except Exception:
        return False


def tasklist_pid_running(pid: Optional[int]) -> bool:
    if not pid:
        return False
    try:
        result = subprocess.run(["tasklist", "/FI", f"PID eq {int(pid)}"], capture_output=True, text=True, timeout=5)
        return str(pid) in result.stdout
    except Exception:
        return pid_running(pid)


def get_pid_from_lock() -> Optional[int]:
    if not LOCK_PATH.exists():
        return None
    try:
        txt = LOCK_PATH.read_text(encoding="utf-8", errors="ignore").strip()
        if not txt:
            return None
        # Accept either raw PID or JSON-ish lock formats.
        if txt.isdigit():
            return int(txt)
        try:
            data = json.loads(txt)
            for key in ("pid", "process_id"):
                if key in data and str(data[key]).isdigit():
                    return int(data[key])
        except Exception:
            pass
        for token in txt.replace("=", " ").replace(":", " ").replace(",", " ").split():
            if token.isdigit():
                return int(token)
    except Exception:
        return None
    return None


def clear_stale_lock_if_safe() -> bool:
    if not LOCK_PATH.exists():
        return False
    lock_pid = get_pid_from_lock()
    if lock_pid and tasklist_pid_running(lock_pid):
        return False
    # If lock has no PID or dead PID, it is stale enough for supervisor recovery.
    try:
        stale_name = LOCK_PATH.with_suffix(LOCK_PATH.suffix + f".stale_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
        LOCK_PATH.replace(stale_name)
        log(f"STALE_LOCK_MOVED {LOCK_PATH.name} -> {stale_name.name}")
        return True
    except Exception as exc:
        log(f"STALE_LOCK_CLEAR_FAILED {exc}")
        return False


def scanner_process_running(state: Optional[Dict[str, Any]] = None) -> bool:
    state = state or read_state()
    pid = state.get("pid")
    if tasklist_pid_running(pid):
        return True
    lock_pid = get_pid_from_lock()
    if lock_pid and tasklist_pid_running(lock_pid):
        state["pid"] = lock_pid
        state["status"] = "RUNNING"
        write_state(state)
        return True
    return False


def start_scanner(reason: str = "manual_or_autostart") -> Dict[str, Any]:
    state = read_state()
    if scanner_process_running(state):
        state["status"] = "RUNNING"
        state["last_error"] = ""
        write_state(state)
        return {"ok": True, "action": "already_running", "pid": state.get("pid"), "status": state["status"]}

    clear_stale_lock_if_safe()

    if not SCANNER_PATH.exists():
        state["status"] = "ERROR"
        state["last_error"] = f"Scanner file missing: {SCANNER_PATH}"
        write_state(state)
        return {"ok": False, "action": "start_failed", "error": state["last_error"]}

    py = str(PYTHON_EXE if PYTHON_EXE.exists() else sys.executable)
    try:
        # New console keeps long scanner process separate from Streamlit. stdout/stderr go to log file.
        log_file = (LOGS / "scanner_process_v16_2.log").open("a", encoding="utf-8")
        proc = subprocess.Popen(
            [py, str(SCANNER_PATH)],
            cwd=str(ROOT),
            stdout=log_file,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NEW_CONSOLE if hasattr(subprocess, "CREATE_NEW_CONSOLE") else 0,
        )
        state["pid"] = proc.pid
        state["status"] = "RUNNING"
        state["last_start_utc"] = utc_now()
        state["last_error"] = ""
        write_state(state)
        log(f"SCANNER_STARTED pid={proc.pid} reason={reason}")
        return {"ok": True, "action": "started", "pid": proc.pid, "status": "RUNNING"}
    except Exception as exc:
        state["status"] = "ERROR"
        state["last_error"] = str(exc)
        write_state(state)
        log(f"SCANNER_START_FAILED {exc}")
        return {"ok": False, "action": "start_failed", "error": str(exc)}


def stop_scanner(reason: str = "manual_stop") -> Dict[str, Any]:
    state = read_state()
    pid = state.get("pid") or get_pid_from_lock()
    stopped = False
    error = ""
    if pid and tasklist_pid_running(pid):
        try:
            subprocess.run(["taskkill", "/PID", str(int(pid)), "/T", "/F"], capture_output=True, text=True, timeout=10)
            stopped = True
        except Exception as exc:
            error = str(exc)
            log(f"SCANNER_STOP_FAILED pid={pid} error={exc}")
    if LOCK_PATH.exists():
        try:
            LOCK_PATH.unlink()
            log("LOCK_REMOVED_ON_STOP")
        except Exception as exc:
            log(f"LOCK_REMOVE_FAILED {exc}")
    state["pid"] = None
    state["status"] = "STOPPED" if not error else "ERROR"
    state["last_stop_utc"] = utc_now()
    state["last_error"] = error
    write_state(state)
    log(f"SCANNER_STOPPED reason={reason} stopped={stopped}")
    return {"ok": not bool(error), "action": "stopped", "stopped_process": stopped, "error": error, "status": state["status"]}


def supervise_once() -> Dict[str, Any]:
    state = read_state()
    state["last_check_utc"] = utc_now()
    running = scanner_process_running(state)
    lock_exists = LOCK_PATH.exists()
    stale_lock_cleared = False

    if not running and lock_exists:
        stale_lock_cleared = clear_stale_lock_if_safe()

    if state.get("enabled", True) and state.get("autostart", True):
        running_after_lock = scanner_process_running(state)
        if not running_after_lock:
            result = start_scanner("supervisor_autostart")
            state = read_state()
            return {"supervisor": "autostart_attempted", "start_result": result, "state": state, "stale_lock_cleared": stale_lock_cleared}

    state["status"] = "RUNNING" if scanner_process_running(state) else "STOPPED"
    write_state(state)
    return {"supervisor": "checked", "state": state, "stale_lock_cleared": stale_lock_cleared}


def get_status() -> Dict[str, Any]:
    state = read_state()
    running = scanner_process_running(state)
    state["status"] = "RUNNING" if running else state.get("status", "STOPPED")
    status = {
        "generated_utc": utc_now(),
        "running": running,
        "pid": state.get("pid"),
        "status": state.get("status"),
        "autostart": bool(state.get("autostart", True)),
        "enabled": bool(state.get("enabled", True)),
        "restart_on_crash": bool(state.get("restart_on_crash", True)),
        "lock_exists": LOCK_PATH.exists(),
        "lock_pid": get_pid_from_lock(),
        "last_start_utc": state.get("last_start_utc"),
        "last_stop_utc": state.get("last_stop_utc"),
        "last_check_utc": state.get("last_check_utc"),
        "last_error": state.get("last_error", ""),
        "log_path": str(LOG_PATH),
        "state_path": str(STATE_PATH),
        "safety": state.get("safety", DEFAULT_STATE["safety"]),
    }
    write_state(state)
    return status


def set_autostart(value: bool) -> Dict[str, Any]:
    state = read_state()
    state["autostart"] = bool(value)
    write_state(state)
    log(f"AUTOSTART_SET {value}")
    return get_status()


def main(argv: list[str]) -> int:
    cmd = argv[1].lower() if len(argv) > 1 else "status"
    if cmd == "start":
        print(json.dumps(start_scanner("cli_start"), indent=2))
    elif cmd == "stop":
        print(json.dumps(stop_scanner("cli_stop"), indent=2))
    elif cmd == "restart":
        stop_scanner("cli_restart")
        time.sleep(1)
        print(json.dumps(start_scanner("cli_restart"), indent=2))
    elif cmd == "supervise":
        print(json.dumps(supervise_once(), indent=2))
    elif cmd == "autostart-on":
        print(json.dumps(set_autostart(True), indent=2))
    elif cmd == "autostart-off":
        print(json.dumps(set_autostart(False), indent=2))
    elif cmd == "status":
        print(json.dumps(get_status(), indent=2))
    else:
        print("Usage: scanner_supervisor_v16_2.py [status|start|stop|restart|supervise|autostart-on|autostart-off]")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
