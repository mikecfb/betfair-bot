from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "Engines") not in sys.path:
    sys.path.insert(0, str(ROOT / "Engines"))

from paper_session_runtime import connect_db, ensure_paper_session_schema, get_active_session, write_session_file, utc_now


def init_schema():
    with connect_db() as conn:
        ensure_paper_session_schema(conn)
        conn.execute("PRAGMA user_version = 1332")
        conn.commit()
        session = get_active_session(conn)
    write_session_file(session)
    print("Paper session schema ready.")
    show_active()


def list_sessions():
    with connect_db() as conn:
        ensure_paper_session_schema(conn)
        rows = conn.execute("""
        SELECT
            s.id, s.session_name, s.created_utc, s.activated_utc, s.closed_utc,
            s.starting_bank, s.active, s.notes,
            COALESCE(COUNT(t.id), 0) AS trades,
            COALESCE(SUM(CASE WHEN UPPER(COALESCE(t.actual_result,'')) != 'OPEN'
                              THEN COALESCE(t.actual_net_profit,0) ELSE 0 END), 0) AS closed_pnl
        FROM paper_sessions s
        LEFT JOIN paper_trades t ON t.session_id = s.id
        GROUP BY s.id
        ORDER BY s.id DESC
        """).fetchall()

    print("\nPAPER TRADING SESSIONS")
    print("=" * 100)
    for row in rows:
        sid, name, created, activated, closed, bank, active, notes, trades, pnl = row
        marker = "ACTIVE" if active else ("CLOSED" if closed else "inactive")
        balance = float(bank or 0) + float(pnl or 0)
        print(f"{sid:>3} | {marker:8} | £{float(bank):.2f} start | £{balance:.2f} balance | trades={trades} | {name}")
        print(f"      created={created} activated={activated or ''} closed={closed or ''}")


def create_session(name: str, bank: float, notes: str = ""):
    with connect_db() as conn:
        ensure_paper_session_schema(conn)
        conn.execute("UPDATE paper_sessions SET active = 0")
        now = utc_now()
        conn.execute("""
        INSERT INTO paper_sessions (session_name, created_utc, starting_bank, active, notes, activated_utc)
        VALUES (?, ?, ?, 1, ?, ?)
        """, (name, now, float(bank), notes, now))
        conn.commit()
        session = get_active_session(conn)
    write_session_file(session)
    print(f"Created and activated session: {name}")
    print(f"Starting bank: £{bank:.2f}")


def activate_session(session_id: int):
    with connect_db() as conn:
        ensure_paper_session_schema(conn)
        row = conn.execute("SELECT id, session_name FROM paper_sessions WHERE id = ?", (session_id,)).fetchone()
        if not row:
            raise SystemExit(f"No session found with id {session_id}")
        conn.execute("UPDATE paper_sessions SET active = 0")
        conn.execute("UPDATE paper_sessions SET active = 1, activated_utc = COALESCE(activated_utc, ?) WHERE id = ?", (utc_now(), session_id))
        conn.commit()
        session = get_active_session(conn)
    write_session_file(session)
    print(f"Activated session #{session_id}: {row[1]}")


def close_session(session_id: int, reason: str, force: bool = False):
    with connect_db() as conn:
        ensure_paper_session_schema(conn)
        open_count = conn.execute("""
        SELECT COUNT(*) FROM paper_trades
        WHERE session_id = ? AND UPPER(COALESCE(actual_result,'')) = 'OPEN'
        """, (session_id,)).fetchone()[0]
        if open_count and not force:
            raise SystemExit(f"Session has {open_count} open trades. Use --force only if you really mean it.")
        conn.execute("""
        UPDATE paper_sessions
        SET active = 0, closed_utc = COALESCE(closed_utc, ?), close_reason = ?
        WHERE id = ?
        """, (utc_now(), reason, session_id))
        conn.commit()
        session = get_active_session(conn)
    write_session_file(session)
    print(f"Closed session #{session_id}: {reason}")


def show_active():
    with connect_db() as conn:
        ensure_paper_session_schema(conn)
        session = get_active_session(conn)
    if not session:
        print("No active paper session.")
    else:
        print("ACTIVE PAPER SESSION")
        print("=" * 80)
        for k, v in session.items():
            print(f"{k}: {v}")


def main():
    parser = argparse.ArgumentParser(description="Paper session manager v13.3.2")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("init")
    sub.add_parser("list")
    sub.add_parser("active")
    create = sub.add_parser("create")
    create.add_argument("--name", required=True)
    create.add_argument("--bank", type=float, default=1000.0)
    create.add_argument("--notes", default="")
    activate = sub.add_parser("activate")
    activate.add_argument("--id", type=int, required=True)
    close = sub.add_parser("close")
    close.add_argument("--id", type=int, required=True)
    close.add_argument("--reason", required=True)
    close.add_argument("--force", action="store_true")
    args = parser.parse_args()

    if args.command == "init":
        init_schema()
    elif args.command == "list":
        list_sessions()
    elif args.command == "active":
        show_active()
    elif args.command == "create":
        create_session(args.name, args.bank, args.notes)
    elif args.command == "activate":
        activate_session(args.id)
    elif args.command == "close":
        close_session(args.id, args.reason, args.force)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
