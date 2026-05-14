from __future__ import annotations

from pathlib import Path
import sqlite3
import shutil
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "Engines") not in sys.path:
    sys.path.insert(0, str(ROOT / "Engines"))

from paper_session_runtime import connect_db, ensure_paper_session_schema, get_active_session, write_session_file

DB = ROOT / "betfair_trading_lab.db"
BACKUPS = ROOT / "Backups"


def backup_db() -> Path:
    BACKUPS.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_UTC")
    out = BACKUPS / f"betfair_trading_lab_pre_v13_3_2_{stamp}.db"
    src = sqlite3.connect(DB)
    dst = sqlite3.connect(out)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return out


def main():
    print("=" * 80)
    print("V13.3.2 PAPER SESSION MIGRATION")
    print("=" * 80)
    if not DB.exists():
        raise SystemExit(f"Database not found: {DB}")
    backup = backup_db()
    print(f"Backup created: {backup}")

    with connect_db() as conn:
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
        except Exception as exc:
            print(f"WAL setup warning: {exc}")
        ensure_paper_session_schema(conn)
        conn.execute("PRAGMA user_version = 1332")
        conn.commit()
        session = get_active_session(conn)
    write_session_file(session)

    print("Migration complete.")
    print("Active session:")
    print(session)


if __name__ == "__main__":
    main()
