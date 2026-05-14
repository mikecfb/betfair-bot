from pathlib import Path
import sqlite3
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "betfair_trading_lab.db"

st.set_page_config(page_title="Session-Aware Paper Trading", page_icon="💷", layout="wide")
st.title("💷 Session-Aware Paper Trading v13.3.2")
st.caption("Active session banking, trade attribution and legacy isolation. Now with fewer invisible accounts, a bold innovation apparently.")


def connect():
    return sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)


def table_exists(conn, table):
    return conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


def col_exists(conn, table, col):
    if not table_exists(conn, table):
        return False
    return col in [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]


@st.cache_data(ttl=10)
def load_data():
    if not DB_PATH.exists():
        return pd.DataFrame(), pd.DataFrame()
    with connect() as conn:
        if not table_exists(conn, "paper_sessions"):
            return pd.DataFrame(), pd.DataFrame()
        sessions = pd.read_sql_query("""
            SELECT id, session_name, created_utc, activated_utc, closed_utc,
                   close_reason, starting_bank, active, notes
            FROM paper_sessions ORDER BY id DESC
        """, conn)
        if table_exists(conn, "paper_trades"):
            if col_exists(conn, "paper_trades", "session_id"):
                trades = pd.read_sql_query("SELECT * FROM paper_trades", conn)
            else:
                trades = pd.read_sql_query("SELECT *, NULL AS session_id FROM paper_trades", conn)
        else:
            trades = pd.DataFrame()
    return sessions, trades


def summarise(sessions, trades):
    rows = []
    if sessions.empty:
        return pd.DataFrame()
    for _, s in sessions.iterrows():
        sid = int(s["id"])
        stt = trades[trades["session_id"].fillna(-1).astype(int) == sid].copy() if not trades.empty else pd.DataFrame()
        if stt.empty:
            closed = pd.DataFrame(); pnl=0.0; wins=losses=open_count=0
        else:
            result_col = "actual_result" if "actual_result" in stt.columns else None
            pnl_col = "actual_net_profit" if "actual_net_profit" in stt.columns else None
            if result_col:
                open_count = int((stt[result_col].astype(str).str.upper() == "OPEN").sum())
                closed = stt[stt[result_col].astype(str).str.upper() != "OPEN"].copy()
            else:
                open_count = 0; closed = stt
            pnl = float(closed[pnl_col].fillna(0).sum()) if pnl_col and not closed.empty else 0.0
            wins = int((closed[pnl_col].fillna(0) > 0).sum()) if pnl_col and not closed.empty else 0
            losses = int((closed[pnl_col].fillna(0) < 0).sum()) if pnl_col and not closed.empty else 0
        closed_count = len(closed)
        strike = round(wins / closed_count * 100, 1) if closed_count else 0.0
        start = float(s["starting_bank"] or 0)
        rows.append({
            "session_id": sid, "session_name": s["session_name"], "active": int(s["active"] or 0),
            "closed_utc": s["closed_utc"], "starting_bank": start,
            "current_balance": round(start + pnl, 2), "closed_pnl": round(pnl, 2),
            "trades": len(stt), "open_trades": open_count, "closed_trades": closed_count,
            "wins": wins, "losses": losses, "strike_rate": strike,
        })
    return pd.DataFrame(rows)


if st.button("Refresh session data"):
    st.cache_data.clear()
    st.rerun()

sessions, trades = load_data()
if sessions.empty:
    st.error("No paper_sessions table found. Run .\\run_v13_3_2_migrate_sessions.bat first.")
    st.stop()
summary = summarise(sessions, trades)
active_rows = summary[summary["active"] == 1]

if active_rows.empty:
    st.error("No active paper session. Create or activate a session.")
else:
    a = active_rows.iloc[0]
    c1,c2,c3,c4 = st.columns(4)
    c1.metric("Active session", a["session_name"])
    c2.metric("Starting bank", f"£{float(a['starting_bank']):,.2f}")
    c3.metric("Current balance", f"£{float(a['current_balance']):,.2f}")
    c4.metric("Closed P/L", f"£{float(a['closed_pnl']):,.2f}")
    c5,c6,c7,c8 = st.columns(4)
    c5.metric("Trades", int(a["trades"]))
    c6.metric("Open trades", int(a["open_trades"]))
    c7.metric("Closed trades", int(a["closed_trades"]))
    c8.metric("Strike rate", f"{float(a['strike_rate']):.1f}%")

st.divider()
st.subheader("All paper sessions")
view = summary.merge(sessions[["id", "created_utc", "activated_utc", "close_reason", "notes"]], left_on="session_id", right_on="id", how="left")
st.dataframe(view.drop(columns=["id"], errors="ignore"), use_container_width=True, hide_index=True)

st.divider()
st.subheader("Session selector")
opts = ["Active session", "All sessions", "Legacy / untagged"] + [f"{int(r.session_id)} - {r.session_name}" for _, r in summary.iterrows()]
choice = st.selectbox("View trades for", opts)

if trades.empty:
    st.info("No paper trades found.")
else:
    show = trades.copy()
    if choice == "Active session" and not active_rows.empty:
        sid = int(active_rows.iloc[0]["session_id"])
        show = show[show["session_id"].fillna(-1).astype(int) == sid]
    elif choice == "Legacy / untagged":
        show = show[show["session_id"].isna()]
    elif choice != "All sessions":
        sid = int(choice.split(" - ")[0])
        show = show[show["session_id"].fillna(-1).astype(int) == sid]
    preferred = ["session_id","opened_time_utc","closed_time_utc","actual_result","event_name","market_name","runner_name","entry_price","exit_price","actual_net_profit","notes"]
    cols = [c for c in preferred if c in show.columns]
    st.dataframe(show[cols].sort_values(cols[1] if len(cols)>1 else cols[0], ascending=False), use_container_width=True, hide_index=True)
