from __future__ import annotations

import json
import py_compile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DASH = ROOT / "Dashboards" / "executive_command_centre_v16_1.py"
STATE = ROOT / "Core" / "State"
LOGS = ROOT / "Logs"


def require(path: Path, label: str) -> None:
    if not path.exists():
        raise SystemExit(f"MISSING {label}: {path}")
    print(f"OK found: {label}")


def main() -> None:
    print("Running v16.3.1 verification...")
    require(DASH, "dashboard")
    py_compile.compile(str(DASH), doraise=True)
    print("OK syntax: Dashboards\\executive_command_centre_v16_1.py")

    text = DASH.read_text(encoding="utf-8", errors="ignore")
    checks = {
        "Logs tab": "Logs" in text and "logs_tab" in text,
        "selected log preview": "render_selected_log_preview" in text,
        "task state tracking": "command_centre_task_state_v16_3_1.json" in text,
        "safe log slug": "_safe_log_slug" in text,
        "direct log reader": "read_log_tail" in text,
    }
    for name, ok in checks.items():
        if not ok:
            raise SystemExit(f"FAILED check: {name}")
        print(f"OK check: {name}")

    STATE.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    print("OK folders: Logs and Core\\State")
    print("v16.3.1 verification complete. Operator log UX repair is installed.")


if __name__ == "__main__":
    main()
