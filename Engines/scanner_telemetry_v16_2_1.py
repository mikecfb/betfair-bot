from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
EXPORTS = ROOT / "Exports"
LOGS = ROOT / "Logs"
STATE_DIR = ROOT / "Core" / "State"
DB_PATH = ROOT / "betfair_trading_lab.db"
SUPERVISOR_STATE = STATE_DIR / "scanner_supervisor_state_v16_2.json"
SUPERVISOR_LOG = LOGS / "scanner_supervisor_v16_2.log"
TELEMETRY_OUT = EXPORTS / "scanner_telemetry_status_v16_2_1.json"
EXPORTS.mkdir(parents=True, exist_ok=True)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_json(path: Path) -> Dict[str, Any]:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def safe_csv(path: Path) -> pd.DataFrame:
    try:
        if path.exists():
            return pd.read_csv(path)
    except Exception:
        pass
    return pd.DataFrame()


def age_seconds(iso: Any) -> Optional[float]:
    if not iso:
        return None
    try:
        text = str(iso).replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (datetime.now(timezone.utc) - dt.astimezone(timezone.utc)).total_seconds())
    except Exception:
        return None


def human_age(seconds: Optional[float]) -> str:
    if seconds is None:
        return "unknown"
    if seconds < 60:
        return f"{int(seconds)}s ago"
    if seconds < 3600:
        return f"{int(seconds // 60)}m ago"
    return f"{seconds / 3600:.1f}h ago"


def _table_names(conn: sqlite3.Connection) -> List[str]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    return [r[0] for r in rows]


def _read_latest_scan_run() -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    if not DB_PATH.exists():
        return {}, []
    try:
        conn = sqlite3.connect(DB_PATH, timeout=10, check_same_thread=False)
        try:
            tables = set(_table_names(conn))
            if "scan_runs" not in tables:
                return {}, []
            cols = [r[1] for r in conn.execute("PRAGMA table_info(scan_runs)").fetchall()]
            order_col = None
            for c in ("started_utc", "finished_utc", "scan_time_utc", "created_utc", "generated_utc", "id"):
                if c in cols:
                    order_col = c
                    break
            order_clause = f"ORDER BY {order_col} DESC" if order_col else ""
            df = pd.read_sql_query(f"SELECT * FROM scan_runs {order_clause} LIMIT 5", conn)
        finally:
            conn.close()
    except Exception:
        return {}, []
    if df.empty:
        return {}, []
    latest = df.iloc[0].to_dict()
    return latest, df.to_dict(orient="records")


def _first_value(row: Dict[str, Any], contains: List[str], exact: List[str] | None = None, default: Any = None) -> Any:
    exact = exact or []
    lower_map = {str(k).lower(): k for k in row.keys()}
    for e in exact:
        if e.lower() in lower_map:
            return row.get(lower_map[e.lower()], default)
    for key in row.keys():
        lk = str(key).lower()
        if all(part in lk for part in contains):
            return row.get(key, default)
    return default


def _intish(v: Any, default: int = 0) -> int:
    try:
        if pd.isna(v):
            return default
        return int(float(v))
    except Exception:
        return default


def _regions_from_value(v: Any) -> str:
    if v is None:
        return "unknown"
    try:
        if isinstance(v, str) and v.strip().startswith(("{", "[")):
            parsed = json.loads(v)
            if isinstance(parsed, dict):
                return ", ".join(f"{k}:{val}" for k, val in parsed.items()) or "unknown"
            if isinstance(parsed, list):
                return ", ".join(map(str, parsed)) or "unknown"
    except Exception:
        pass
    text = str(v).strip()
    return text if text else "unknown"


def _regional_counts() -> Dict[str, Any]:
    out = {"regional_rows": 0, "aus_rows": 0, "uk_ie_rows": 0}
    for path in [ROOT / "regional_research_candidates.csv", EXPORTS / "regional_research_candidates.csv"]:
        df = safe_csv(path)
        if not df.empty:
            out["regional_rows"] = int(len(df))
            region_col = None
            for c in df.columns:
                if str(c).lower() in ("region", "market_region") or "region" in str(c).lower():
                    region_col = c
                    break
            if region_col:
                vals = df[region_col].astype(str).str.upper()
                out["aus_rows"] = int(vals.str.contains("AUS|AU", regex=True).sum())
                out["uk_ie_rows"] = int(vals.str.contains("UK_IE|GB|IE", regex=True).sum())
            break
    return out


def _paper_visibility() -> Dict[str, Any]:
    summary_paths = [EXPORTS / "paper_trade_visibility_summary_v14_9.csv", ROOT / "paper_trade_visibility_summary_v14_9.csv"]
    detail_paths = [EXPORTS / "paper_trade_visibility_detail_v14_9.csv", ROOT / "paper_trade_visibility_detail_v14_9.csv"]
    out = {"visible_trade_rows": 0, "visible_profit": 0.0, "open_rows": 0, "closed_rows": 0}
    for path in detail_paths:
        df = safe_csv(path)
        if not df.empty:
            out["visible_trade_rows"] = int(len(df))
            if "profit" in df.columns:
                out["visible_profit"] = float(pd.to_numeric(df["profit"], errors="coerce").fillna(0).sum())
            if "result" in df.columns:
                result = df["result"].astype(str).str.upper()
                out["open_rows"] = int(result.eq("OPEN").sum())
                out["closed_rows"] = int(len(df) - out["open_rows"])
            break
    return out


def _confidence_best() -> Dict[str, Any]:
    for path in [ROOT / "behavioural_confidence_summary_v14_4.csv", EXPORTS / "behavioural_confidence_summary_v14_4.csv"]:
        df = safe_csv(path)
        if not df.empty:
            sort_col = None
            for c in ("avg_confidence", "median_confidence", "priority_rate", "avg_persistence"):
                if c in df.columns:
                    sort_col = c
                    break
            if sort_col:
                df[sort_col] = pd.to_numeric(df[sort_col], errors="coerce")
                df = df.sort_values(sort_col, ascending=False)
            row = df.iloc[0].to_dict()
            return {
                "best_archetype": str(row.get("behavioural_archetype", row.get("archetype", "unknown"))),
                "best_confidence": float(pd.to_numeric(pd.Series([row.get("avg_confidence", row.get("median_confidence", 0))]), errors="coerce").fillna(0).iloc[0]),
            }
    return {"best_archetype": "No data", "best_confidence": 0.0}


def latest_log_lines(path: Path, n: int = 12) -> List[str]:
    try:
        if not path.exists():
            return []
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        return lines[-n:]
    except Exception:
        return []


def build_scanner_telemetry() -> Dict[str, Any]:
    supervisor = safe_json(SUPERVISOR_STATE)
    latest_scan, scan_history = _read_latest_scan_run()

    scan_time = _first_value(latest_scan, [], ["finished_utc", "started_utc", "scan_time_utc", "created_utc", "generated_utc"], None)
    last_age = age_seconds(scan_time)

    markets = _intish(_first_value(latest_scan, ["markets"], ["markets_found", "market_count", "markets_seen", "total_markets"], 0))
    runners = _intish(_first_value(latest_scan, ["runners"], ["runners_seen", "runner_count", "total_runners"], 0))
    candidates = _intish(_first_value(latest_scan, ["candidates"], ["candidates_found", "candidate_count", "total_candidates"], 0))
    paper_opened = _intish(_first_value(latest_scan, ["paper", "opened"], ["paper_trades_opened", "trades_opened"], 0))
    regions = _regions_from_value(_first_value(latest_scan, ["regions"], ["regions_found_json", "regions_found", "market_regions"], None))

    running = str(supervisor.get("status", "")).upper() == "RUNNING" or bool(supervisor.get("running"))
    # If supervisor says a PID exists and the last scan is recent-ish, call it active even if status text is stale.
    if supervisor.get("pid") and last_age is not None and last_age < 600:
        running = True

    health = "GOOD" if running else "STOPPED"
    if running and last_age is not None and last_age > 420:
        health = "STALE_HEARTBEAT"
    if supervisor.get("last_error"):
        health = "WARNING"

    data = {
        "generated_utc": utc_now(),
        "scanner_running": running,
        "scanner_status": supervisor.get("status", "UNKNOWN"),
        "scanner_health": health,
        "pid": supervisor.get("pid"),
        "lock_exists": bool(supervisor.get("lock_exists")) or (ROOT / ".betfair_scanner_v14_7.lock").exists(),
        "last_error": supervisor.get("last_error", ""),
        "last_scan_time": str(scan_time) if scan_time else "unknown",
        "last_scan_age_seconds": last_age,
        "last_scan_age_text": human_age(last_age),
        "markets_found": markets,
        "runners_seen": runners,
        "candidates_found": candidates,
        "paper_trades_opened": paper_opened,
        "regions_found": regions,
        "recent_scan_runs": scan_history,
        "supervisor_log_tail": latest_log_lines(SUPERVISOR_LOG, 12),
    }
    data.update(_regional_counts())
    data.update(_paper_visibility())
    data.update(_confidence_best())
    TELEMETRY_OUT.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    return data


if __name__ == "__main__":
    print(json.dumps(build_scanner_telemetry(), indent=2, default=str))
