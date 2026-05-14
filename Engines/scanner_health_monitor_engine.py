from pathlib import Path
import json
import sqlite3
from datetime import datetime, timezone
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "betfair_trading_lab.db"
SUMMARY_CSV = ROOT / "scanner_health_summary.csv"
EVENTS_CSV = ROOT / "scanner_health_events.csv"
RECOMMENDATIONS_JSON = ROOT / "scanner_health_recommendations.json"
STALE_EXPORT_MINUTES = 60


def utc_now():
    return datetime.now(timezone.utc)


def safe_mtime(path: Path):
    if not path.exists():
        return None
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)


def table_exists(conn, table_name: str) -> bool:
    row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table_name,)).fetchone()
    return row is not None


def column_exists(conn, table, column):
    if not table_exists(conn, table):
        return False
    return column in [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]


def count_table(conn, table_name: str):
    if not table_exists(conn, table_name):
        return None
    return pd.read_sql_query(f"SELECT COUNT(*) as cnt FROM {table_name}", conn).iloc[0]["cnt"]


def latest_scan_time(conn):
    if table_exists(conn, "scan_runs"):
        try:
            return pd.read_sql_query("SELECT MAX(scan_time_utc) AS latest FROM scan_runs", conn).iloc[0]["latest"]
        except Exception:
            pass
    if table_exists(conn, "price_snapshots"):
        try:
            return pd.read_sql_query("SELECT MAX(scan_time_utc) AS latest FROM price_snapshots", conn).iloc[0]["latest"]
        except Exception:
            pass
    return None


def add_db_health(conn, rows):
    snapshot_table = "price_snapshots" if table_exists(conn, "price_snapshots") else ("market_snapshots" if table_exists(conn, "market_snapshots") else None)
    if snapshot_table:
        rows.append({"component": snapshot_table, "status": "OK", "detail": int(count_table(conn, snapshot_table))})
    else:
        rows.append({"component": "snapshots", "status": "MISSING", "detail": "No snapshot table found"})
    for table in ["candidates", "paper_trades", "scan_runs", "paper_sessions"]:
        cnt = count_table(conn, table)
        rows.append({"component": table, "status": "OK" if cnt is not None else "MISSING", "detail": int(cnt) if cnt is not None else f"{table} missing"})

    latest = latest_scan_time(conn)
    if latest:
        latest_dt = pd.to_datetime(latest, utc=True, errors="coerce")
        age = (utc_now() - latest_dt.to_pydatetime()).total_seconds() / 60
        rows.append({"component": "scanner_heartbeat", "status": "STALE" if age > 15 else "OK", "detail": f"last scan {round(age,1)} minutes ago"})
    else:
        rows.append({"component": "scanner_heartbeat", "status": "MISSING", "detail": "No scan timestamp found"})


def add_session_health(conn, rows):
    if not table_exists(conn, "paper_sessions"):
        rows.append({"component": "active_session_count", "status": "MISSING", "detail": "paper_sessions missing"})
        return
    active_count = conn.execute("SELECT COUNT(*) FROM paper_sessions WHERE active = 1").fetchone()[0]
    rows.append({"component": "active_session_count", "status": "OK" if active_count == 1 else "ERROR", "detail": active_count})
    if table_exists(conn, "paper_trades") and column_exists(conn, "paper_trades", "session_id"):
        null_count = conn.execute("SELECT COUNT(*) FROM paper_trades WHERE session_id IS NULL").fetchone()[0]
        rows.append({"component": "untagged_paper_trades_total", "status": "OK" if null_count == 0 else "WARNING", "detail": null_count})
        open_closed = conn.execute("""
        SELECT COUNT(*)
        FROM paper_trades t
        JOIN paper_sessions s ON s.id = t.session_id
        WHERE s.closed_utc IS NOT NULL AND UPPER(COALESCE(t.actual_result,'')) = 'OPEN'
        """).fetchone()[0]
        rows.append({"component": "open_trades_on_closed_sessions", "status": "OK" if open_closed == 0 else "ERROR", "detail": open_closed})
    else:
        rows.append({"component": "paper_trade_session_tagging", "status": "MISSING", "detail": "paper_trades.session_id missing"})


def build_health_summary():
    rows = []
    rows.append({"component": "database", "status": "OK" if DB_PATH.exists() else "ERROR", "detail": str(DB_PATH)})
    if DB_PATH.exists():
        conn = sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)
        try:
            add_db_health(conn, rows)
            add_session_health(conn, rows)
        finally:
            conn.close()
    now = utc_now()
    exports = [
        "paper_session_summary.csv",
        "trade_lifecycle_summary.csv", "trade_replay_summary.csv", "composite_behaviour_summary.csv",
        "behaviour_stability_summary.csv", "early_behaviour_monitor_summary.csv",
        "adaptive_survival_management_summary.csv", "v12_latest_research_scorecard.csv",
    ]
    for export_name in exports:
        p1 = ROOT / export_name
        p2 = ROOT / "Exports" / export_name
        chosen = p1 if p1.exists() else p2
        mtime = safe_mtime(chosen)
        if mtime is None:
            rows.append({"component": export_name, "status": "MISSING", "detail": "export missing"})
        else:
            age = (now - mtime).total_seconds() / 60
            rows.append({"component": export_name, "status": "STALE" if age > STALE_EXPORT_MINUTES else "OK", "detail": f"{round(age,1)} minutes old"})
    return pd.DataFrame(rows)


def build_events(summary_df):
    events = []
    for _, row in summary_df.iterrows():
        if row["status"] in ["STALE", "ERROR", "MISSING", "WARNING"]:
            events.append({"timestamp_utc": utc_now().isoformat(), "component": row["component"], "status": row["status"], "detail": row["detail"]})
    return pd.DataFrame(events)


def build_recommendations(summary_df):
    recommendations = []
    statuses = set(summary_df["status"].astype(str))
    if "ERROR" in statuses:
        recommendations.append("A core session or database health check is failing. Investigate before leaving scanner unattended.")
    if "WARNING" in statuses:
        recommendations.append("Session tagging warning detected. Check untagged paper trades and active session status.")
    if "STALE" in statuses:
        recommendations.append("One or more scans or research exports are stale. Run scanner or research cycle as appropriate.")
    if "MISSING" in statuses:
        recommendations.append("Some expected tables or exports are missing. Run the related engine or confirm the feature is installed.")
    if not recommendations:
        recommendations.append("System health looks stable. Continue gathering behavioural evidence.")
    return {"generated_utc": utc_now().isoformat(), "recommendations": recommendations}


def main():
    print("=" * 80)
    print("SCANNER HEALTH & AUTOMATION MONITOR v13.3.2")
    print("=" * 80)
    summary = build_health_summary()
    events = build_events(summary)
    recs = build_recommendations(summary)
    summary.to_csv(SUMMARY_CSV, index=False)
    events.to_csv(EVENTS_CSV, index=False)
    RECOMMENDATIONS_JSON.write_text(json.dumps(recs, indent=2), encoding="utf-8")
    print(summary.to_string(index=False))
    print("\nSaved:")
    print("- scanner_health_summary.csv")
    print("- scanner_health_events.csv")
    print("- scanner_health_recommendations.json")


if __name__ == "__main__":
    main()
