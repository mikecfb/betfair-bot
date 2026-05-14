from __future__ import annotations

from pathlib import Path
import json
import sqlite3
from datetime import datetime, timezone
from typing import Optional, Dict, Any

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "betfair_trading_lab.db"
SESSION_FILE = ROOT / "paper_trading_session.json"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)
    conn.execute("PRAGMA busy_timeout = 20000")
    try:
        conn.execute("PRAGMA foreign_keys = ON")
    except Exception:
        pass
    return conn


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    ).fetchone()
    return row is not None


def column_exists(conn: sqlite3.Connection, table: str, column: str) -> bool:
    if not table_exists(conn, table):
        return False
    return column in [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]


def ensure_column(conn: sqlite3.Connection, table: str, column: str, col_type: str) -> None:
    if table_exists(conn, table) and not column_exists(conn, table, column):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")


def ensure_paper_session_schema(conn: sqlite3.Connection) -> None:
    conn.execute("""
    CREATE TABLE IF NOT EXISTS paper_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_name TEXT NOT NULL UNIQUE,
        created_utc TEXT NOT NULL,
        starting_bank REAL NOT NULL DEFAULT 100.0,
        active INTEGER NOT NULL DEFAULT 0,
        notes TEXT,
        activated_utc TEXT,
        closed_utc TEXT,
        close_reason TEXT
    )
    """)

    ensure_column(conn, "paper_sessions", "activated_utc", "TEXT")
    ensure_column(conn, "paper_sessions", "closed_utc", "TEXT")
    ensure_column(conn, "paper_sessions", "close_reason", "TEXT")

    if table_exists(conn, "paper_trades"):
        ensure_column(conn, "paper_trades", "session_id", "INTEGER")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_paper_trades_session_id ON paper_trades(session_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_paper_trades_session_result ON paper_trades(session_id, actual_result)")

    # Partial unique index, one active session maximum.
    conn.execute("""
    CREATE UNIQUE INDEX IF NOT EXISTS ux_paper_sessions_one_active
    ON paper_sessions(active)
    WHERE active = 1
    """)

    count = conn.execute("SELECT COUNT(*) FROM paper_sessions").fetchone()[0]
    if count == 0:
        conn.execute("""
        INSERT INTO paper_sessions (session_name, created_utc, starting_bank, active, notes, activated_utc)
        VALUES (?, ?, ?, 1, ?, ?)
        """, (
            "legacy_pre_session_tracking",
            utc_now(),
            100.0,
            "Auto-created session for trades that existed before v13.3 session tracking.",
            utc_now(),
        ))
        legacy_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        if table_exists(conn, "paper_trades") and column_exists(conn, "paper_trades", "session_id"):
            conn.execute("UPDATE paper_trades SET session_id = ? WHERE session_id IS NULL", (legacy_id,))

    # Make sure every active session has an activation time.
    ensure_column(conn, "paper_sessions", "activated_utc", "TEXT")
    conn.execute("UPDATE paper_sessions SET activated_utc = COALESCE(activated_utc, created_utc) WHERE active = 1")


def migrate_if_needed() -> None:
    with connect_db() as conn:
        ensure_paper_session_schema(conn)
        conn.execute("PRAGMA user_version = 1332")
        conn.commit()


def get_active_session(conn: sqlite3.Connection) -> Optional[Dict[str, Any]]:
    if not table_exists(conn, "paper_sessions"):
        ensure_paper_session_schema(conn)
    row = conn.execute("""
        SELECT id, session_name, starting_bank, created_utc, activated_utc, closed_utc
        FROM paper_sessions
        WHERE active = 1
        ORDER BY id DESC
        LIMIT 1
    """).fetchone()
    if not row:
        return None
    return {
        "id": int(row[0]),
        "session_name": row[1],
        "starting_bank": float(row[2] or 0),
        "created_utc": row[3],
        "activated_utc": row[4],
        "closed_utc": row[5],
    }


def get_active_session_id(conn: sqlite3.Connection) -> Optional[int]:
    session = get_active_session(conn)
    return int(session["id"]) if session else None


def write_session_file(session: Optional[Dict[str, Any]]) -> None:
    if session is None:
        payload = {"active_session_id": None, "updated_utc": utc_now()}
    else:
        payload = {
            "active_session_id": session["id"],
            "session_name": session["session_name"],
            "starting_bank": session["starting_bank"],
            "updated_utc": utc_now(),
        }
    SESSION_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
