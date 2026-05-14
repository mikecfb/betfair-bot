from pathlib import Path
import sqlite3
from datetime import datetime, timezone
from typing import Dict, List, Optional

import pandas as pd

try:
    from Engines.research_registry import OUTPUT_REGISTRY, ENGINE_REGISTRY
except Exception:
    from research_registry import OUTPUT_REGISTRY, ENGINE_REGISTRY

ROOT = Path(__file__).resolve().parent.parent
EXPORTS_DIR = ROOT / "Exports"
DB_PATH = ROOT / "betfair_trading_lab.db"
SUMMARY_CSV = ROOT / "research_status_summary.csv"
ALERTS_CSV = ROOT / "research_status_alerts.csv"


def utc_now():
    return datetime.now(timezone.utc)


def first_existing(name: str) -> Optional[Path]:
    for path in [ROOT / name, EXPORTS_DIR / name]:
        if path.exists():
            return path
    return None


def file_status(row: Dict[str, object]) -> Dict[str, object]:
    name = str(row["file"])
    category = str(row.get("category", "unknown"))
    required = bool(row.get("required", False))
    max_age = int(row.get("max_age_minutes", 1440))
    path = first_existing(name)
    now = utc_now()
    result = {"type": "file", "category": category, "name": name, "required": required, "exists": bool(path), "location": str(path.relative_to(ROOT)) if path else "missing", "size_bytes": path.stat().st_size if path else 0, "age_minutes": None, "status": "PASS", "detail": "", "generated_utc": now.isoformat()}
    if not path:
        result["status"] = "FAIL" if required else "WARNING"
        result["detail"] = "Missing required output." if required else "Optional output missing."
        return result
    modified = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    age_minutes = round((now - modified).total_seconds() / 60, 1)
    result["age_minutes"] = age_minutes
    if path.stat().st_size == 0:
        result["status"] = "FAIL" if required else "WARNING"
        result["detail"] = "Output file exists but is empty."
    elif age_minutes > max_age:
        result["status"] = "WARNING"
        result["detail"] = f"Output older than expected threshold of {max_age} minutes."
    else:
        result["status"] = "PASS"
        result["detail"] = "Output present and fresh enough."
    return result


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    return row is not None


def column_exists(conn: sqlite3.Connection, table: str, column: str) -> bool:
    if not table_exists(conn, table):
        return False
    cols = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return any(c[1] == column for c in cols)


def db_health_rows() -> List[Dict[str, object]]:
    now = utc_now().isoformat()
    rows: List[Dict[str, object]] = []
    def add(name, value, status, detail):
        rows.append({"type": "database", "category": "database_health", "name": name, "required": True, "exists": DB_PATH.exists(), "location": DB_PATH.name if DB_PATH.exists() else "missing", "size_bytes": DB_PATH.stat().st_size if DB_PATH.exists() else 0, "age_minutes": None, "status": status, "detail": f"{detail} Value={value}", "generated_utc": now})
    if not DB_PATH.exists():
        add("database_exists", 0, "FAIL", "Database file not found.")
        return rows
    try:
        conn = sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)
        conn.execute("PRAGMA busy_timeout = 20000")
        has_sessions = table_exists(conn, "paper_sessions")
        has_trades = table_exists(conn, "paper_trades")
        add("paper_sessions_table", int(has_sessions), "PASS" if has_sessions else "FAIL", "paper_sessions table availability.")
        add("paper_trades_table", int(has_trades), "PASS" if has_trades else "FAIL", "paper_trades table availability.")
        if has_sessions:
            active = conn.execute("SELECT COUNT(*) FROM paper_sessions WHERE active = 1").fetchone()[0]
            add("active_session_count", active, "PASS" if active == 1 else "FAIL", "There should be exactly one active paper session.")
        if has_trades and column_exists(conn, "paper_trades", "session_id"):
            total = conn.execute("SELECT COUNT(*) FROM paper_trades").fetchone()[0]
            nulls = conn.execute("SELECT COUNT(*) FROM paper_trades WHERE session_id IS NULL").fetchone()[0]
            status = "PASS" if nulls == 0 else "WARNING"
            add("untagged_paper_trades_total", nulls, status, f"Total paper trades={total}; legacy nulls may exist but new trades should be tagged.")
        conn.close()
    except Exception as exc:
        add("database_health_exception", "error", "FAIL", str(exc))
    return rows


def engine_rows() -> List[Dict[str, object]]:
    now = utc_now().isoformat()
    rows = []
    for engine in ENGINE_REGISTRY:
        script = ROOT / "Engines" / str(engine.get("script"))
        rows.append({"type": "engine", "category": engine.get("category", "unknown"), "name": engine.get("engine_id", engine.get("script")), "required": bool(engine.get("required", False)), "exists": script.exists(), "location": str(script.relative_to(ROOT)) if script.exists() else "missing", "size_bytes": script.stat().st_size if script.exists() else 0, "age_minutes": None, "status": "PASS" if script.exists() else ("FAIL" if engine.get("required") else "WARNING"), "detail": engine.get("name", ""), "generated_utc": now})
    return rows


def run_status_check():
    rows: List[Dict[str, object]] = []
    rows.extend(engine_rows())
    rows.extend(file_status(item) for item in OUTPUT_REGISTRY)
    rows.extend(db_health_rows())
    df = pd.DataFrame(rows)
    df.to_csv(SUMMARY_CSV, index=False)
    alerts = df[df["status"].isin(["FAIL", "WARNING"])].copy()
    alerts.to_csv(ALERTS_CSV, index=False)
    print("\nRESEARCH STATUS CHECK COMPLETE\n")
    print(df[["type", "category", "name", "status", "detail"]].to_string(index=False))
    print(f"\nWritten: {SUMMARY_CSV.name}")
    print(f"Written: {ALERTS_CSV.name}")


if __name__ == "__main__":
    run_status_check()
