from __future__ import annotations

from pathlib import Path
import sqlite3
import sys
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "Engines") not in sys.path:
    sys.path.insert(0, str(ROOT / "Engines"))

from paper_session_runtime import connect_db, ensure_paper_session_schema, table_exists, column_exists

OUT = ROOT / "paper_session_summary.csv"


def main():
    with connect_db() as conn:
        ensure_paper_session_schema(conn)
        sessions = pd.read_sql_query("""
            SELECT id, session_name, created_utc, activated_utc, closed_utc,
                   close_reason, starting_bank, active, notes
            FROM paper_sessions
            ORDER BY id DESC
        """, conn)
        if table_exists(conn, "paper_trades"):
            if not column_exists(conn, "paper_trades", "session_id"):
                trades = pd.read_sql_query("SELECT *, NULL AS session_id FROM paper_trades", conn)
            else:
                trades = pd.read_sql_query("SELECT * FROM paper_trades", conn)
        else:
            trades = pd.DataFrame()

    rows = []
    for _, s in sessions.iterrows():
        sid = int(s["id"])
        st = trades[trades["session_id"].fillna(-1).astype(int) == sid].copy() if not trades.empty else pd.DataFrame()
        if st.empty:
            closed = pd.DataFrame()
            open_count = wins = losses = 0
            pnl = 0.0
        else:
            result_col = "actual_result" if "actual_result" in st.columns else None
            pnl_col = "actual_net_profit" if "actual_net_profit" in st.columns else None
            if result_col:
                open_count = int((st[result_col].astype(str).str.upper() == "OPEN").sum())
                closed = st[st[result_col].astype(str).str.upper() != "OPEN"].copy()
            else:
                open_count = 0
                closed = st.copy()
            pnl = float(closed[pnl_col].fillna(0).sum()) if pnl_col and not closed.empty else 0.0
            wins = int((closed[pnl_col].fillna(0) > 0).sum()) if pnl_col and not closed.empty else 0
            losses = int((closed[pnl_col].fillna(0) < 0).sum()) if pnl_col and not closed.empty else 0
        closed_count = len(closed)
        strike_rate = round(wins / closed_count * 100, 1) if closed_count else 0.0
        starting = float(s["starting_bank"] or 0)
        rows.append({
            "session_id": sid,
            "session_name": s["session_name"],
            "active": int(s["active"] or 0),
            "created_utc": s["created_utc"],
            "activated_utc": s.get("activated_utc", None),
            "closed_utc": s.get("closed_utc", None),
            "close_reason": s.get("close_reason", None),
            "starting_bank": starting,
            "current_balance": round(starting + pnl, 2),
            "closed_pnl": round(pnl, 2),
            "trades": len(st),
            "open_trades": open_count,
            "closed_trades": closed_count,
            "wins": wins,
            "losses": losses,
            "strike_rate": strike_rate,
        })
    out = pd.DataFrame(rows)
    out.to_csv(OUT, index=False)
    print("PAPER SESSION SUMMARY v13.3.2")
    print("=" * 80)
    print(out.to_string(index=False))
    print(f"Saved: {OUT.name}")


if __name__ == "__main__":
    main()
