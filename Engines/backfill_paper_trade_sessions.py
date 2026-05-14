from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "Engines") not in sys.path:
    sys.path.insert(0, str(ROOT / "Engines"))

from paper_session_runtime import connect_db, ensure_paper_session_schema, get_active_session_id


def main():
    parser = argparse.ArgumentParser(description="Backfill untagged paper trades into a session. Dry-run by default.")
    parser.add_argument("--session-id", type=int, default=None)
    parser.add_argument("--from-utc", default=None)
    parser.add_argument("--to-utc", default=None)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    with connect_db() as conn:
        ensure_paper_session_schema(conn)
        sid = args.session_id or get_active_session_id(conn)
        if sid is None:
            raise SystemExit("No active session found and no --session-id supplied.")

        where = ["session_id IS NULL"]
        params = []
        if args.from_utc:
            where.append("opened_time_utc >= ?")
            params.append(args.from_utc)
        if args.to_utc:
            where.append("opened_time_utc < ?")
            params.append(args.to_utc)
        sql_where = " AND ".join(where)

        count = conn.execute(f"SELECT COUNT(*) FROM paper_trades WHERE {sql_where}", params).fetchone()[0]
        print(f"Untagged trades matching window: {count}")
        print(f"Target session_id: {sid}")

        if args.apply:
            conn.execute(f"UPDATE paper_trades SET session_id = ? WHERE {sql_where}", [sid] + params)
            conn.commit()
            print("Backfill applied.")
        else:
            print("Dry run only. Add --apply to update rows.")


if __name__ == "__main__":
    main()
