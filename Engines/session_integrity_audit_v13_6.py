from pathlib import Path
import sqlite3
import pandas as pd
from datetime import datetime, timezone, timedelta


ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "betfair_trading_lab.db"
OUTPUT_CSV = ROOT / "session_integrity_summary_v13_6.csv"
DISTRIBUTION_CSV = ROOT / "session_trade_distribution_v13_6.csv"


def connect_db():
    conn = sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 20000")
    return conn


def table_exists(conn, table_name):
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone()
    return row is not None


def column_exists(conn, table_name, column_name):
    if not table_exists(conn, table_name):
        return False
    cols = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return any(col[1] == column_name for col in cols)


def safe_count(conn, sql, params=None):
    try:
        return conn.execute(sql, params or {}).fetchone()[0]
    except Exception:
        return None


def add_row(rows, check, value, status, detail=""):
    rows.append({
        "check": check,
        "value": value,
        "status": status,
        "detail": detail,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
    })


def run_audit():
    rows = []

    if not DB_PATH.exists():
        add_row(
            rows,
            "database_exists",
            0,
            "FAIL",
            f"Database not found at {DB_PATH}",
        )
        audit_df = pd.DataFrame(rows)
        audit_df.to_csv(OUTPUT_CSV, index=False)
        print("\nSESSION INTEGRITY AUDIT COMPLETE - DATABASE MISSING\n")
        print(audit_df)
        print(f"\nWritten: {OUTPUT_CSV}")
        return

    conn = connect_db()

    has_sessions = table_exists(conn, "paper_sessions")
    has_trades = table_exists(conn, "paper_trades")

    add_row(rows, "paper_sessions_table_exists", int(has_sessions), "PASS" if has_sessions else "FAIL")
    add_row(rows, "paper_trades_table_exists", int(has_trades), "PASS" if has_trades else "FAIL")

    if not has_sessions or not has_trades:
        conn.close()
        audit_df = pd.DataFrame(rows)
        audit_df.to_csv(OUTPUT_CSV, index=False)
        print("\nSESSION INTEGRITY AUDIT COMPLETE - REQUIRED TABLES MISSING\n")
        print(audit_df)
        print(f"\nWritten: {OUTPUT_CSV}")
        return

    active_count = safe_count(conn, "SELECT COUNT(*) FROM paper_sessions WHERE active = 1")
    add_row(
        rows,
        "active_session_count",
        active_count,
        "PASS" if active_count == 1 else "FAIL",
        "There should be exactly one active paper session.",
    )

    session_id_col = column_exists(conn, "paper_trades", "session_id")
    add_row(
        rows,
        "paper_trades_session_id_column_exists",
        int(session_id_col),
        "PASS" if session_id_col else "FAIL",
        "Scanner tagging requires paper_trades.session_id.",
    )

    if session_id_col:
        untagged_total = safe_count(conn, "SELECT COUNT(*) FROM paper_trades WHERE session_id IS NULL")
        add_row(
            rows,
            "untagged_paper_trades_total",
            untagged_total,
            "PASS" if untagged_total == 0 else "WARNING",
            "Legacy trades may be expected, but new trades should be tagged.",
        )

        opened_col = column_exists(conn, "paper_trades", "opened_time_utc")
        if opened_col:
            window_start = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
            untagged_recent = safe_count(
                conn,
                '''
                SELECT COUNT(*)
                FROM paper_trades
                WHERE session_id IS NULL
                  AND opened_time_utc >= :window_start
                ''',
                {"window_start": window_start},
            )
            add_row(
                rows,
                "untagged_paper_trades_last_24h",
                untagged_recent,
                "PASS" if untagged_recent == 0 else "FAIL",
                "After session tagging is enabled, this should remain zero.",
            )

    closed_col = column_exists(conn, "paper_sessions", "closed_utc")
    result_col = column_exists(conn, "paper_trades", "actual_result")

    if session_id_col and closed_col and result_col:
        open_on_closed = safe_count(
            conn,
            '''
            SELECT COUNT(*)
            FROM paper_trades t
            JOIN paper_sessions s ON s.id = t.session_id
            WHERE s.closed_utc IS NOT NULL
              AND UPPER(COALESCE(t.actual_result,'')) = 'OPEN'
            ''',
        )
        add_row(
            rows,
            "open_trades_on_closed_sessions",
            open_on_closed,
            "PASS" if open_on_closed == 0 else "FAIL",
            "Closed sessions should not still contain open trades unless deliberately forced.",
        )
    else:
        add_row(
            rows,
            "open_trades_on_closed_sessions",
            "not_checked",
            "INFO",
            "Requires paper_sessions.closed_utc, paper_trades.session_id, and paper_trades.actual_result.",
        )

    total_sessions = safe_count(conn, "SELECT COUNT(*) FROM paper_sessions")
    total_trades = safe_count(conn, "SELECT COUNT(*) FROM paper_trades")

    add_row(rows, "total_sessions", total_sessions, "INFO")
    add_row(rows, "total_paper_trades", total_trades, "INFO")

    if session_id_col:
        by_session = pd.read_sql_query(
            '''
            SELECT
                COALESCE(CAST(session_id AS TEXT), 'NULL') AS session_id,
                COUNT(*) AS trades
            FROM paper_trades
            GROUP BY COALESCE(CAST(session_id AS TEXT), 'NULL')
            ORDER BY trades DESC
            ''',
            conn,
        )
        by_session.to_csv(DISTRIBUTION_CSV, index=False)
        add_row(
            rows,
            "session_trade_distribution_written",
            1,
            "PASS",
            f"Wrote {DISTRIBUTION_CSV.name}",
        )

    conn.close()

    audit_df = pd.DataFrame(rows)
    audit_df.to_csv(OUTPUT_CSV, index=False)

    print("\nSESSION INTEGRITY AUDIT COMPLETE\n")
    print(audit_df)
    print(f"\nWritten: {OUTPUT_CSV}")
    if DISTRIBUTION_CSV.exists():
        print(f"Written: {DISTRIBUTION_CSV}")


if __name__ == "__main__":
    run_audit()
