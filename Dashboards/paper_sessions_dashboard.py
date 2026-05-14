from pathlib import Path
import json
import sqlite3
import sys
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "betfair_trading_lab.db"
EXPORTS = ROOT / "Exports"
ENGINES = ROOT / "Engines"
if str(ENGINES) not in sys.path:
    sys.path.insert(0, str(ENGINES))

try:
    from paper_trade_visibility_bridge_v14_9 import build_visibility_outputs
except Exception:
    build_visibility_outputs = None

st.set_page_config(page_title="Paper Trading Visibility", page_icon="💷", layout="wide")
st.title("💷 Paper Trading Visibility v14.9")
st.caption("Shows actual database paper trades and adaptive replay-simulated paper trades. Because hiding half the evidence was unhelpful, even by software standards.")


def connect():
    return sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)


def table_exists(conn, table):
    return conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


@st.cache_data(ttl=10)
def load_sessions_and_db_trades():
    if not DB_PATH.exists():
        return pd.DataFrame(), pd.DataFrame()
    conn = connect()
    try:
        sessions = pd.DataFrame()
        trades = pd.DataFrame()
        if table_exists(conn, "paper_sessions"):
            sessions = pd.read_sql_query("""
                SELECT id, session_name, created_utc, starting_bank, active, notes
                FROM paper_sessions
                ORDER BY id DESC
            """, conn)
        if table_exists(conn, "paper_trades"):
            cols = [r[1] for r in conn.execute("PRAGMA table_info(paper_trades)").fetchall()]
            if "session_id" in cols:
                trades = pd.read_sql_query("SELECT * FROM paper_trades", conn)
            else:
                trades = pd.read_sql_query("SELECT *, NULL as session_id FROM paper_trades", conn)
    finally:
        conn.close()
    return sessions, trades


def money(x):
    try:
        return f"£{float(x):,.2f}"
    except Exception:
        return "£0.00"


if st.sidebar.button("🔄 Rebuild paper visibility", use_container_width=True):
    if build_visibility_outputs is None:
        st.sidebar.error("v14.9 bridge could not be loaded.")
    else:
        st.sidebar.success("Rebuilt visibility outputs.")
        st.sidebar.json(build_visibility_outputs())

if build_visibility_outputs is not None:
    try:
        build_visibility_outputs()
    except Exception as exc:
        st.warning(f"Visibility bridge warning: {exc}")

sessions, db_trades = load_sessions_and_db_trades()
summary_path = EXPORTS / "paper_trade_visibility_summary_v14_9.csv"
detail_path = EXPORTS / "paper_trade_visibility_detail_v14_9.csv"
summary = pd.read_csv(summary_path) if summary_path.exists() else pd.DataFrame()
detail = pd.read_csv(detail_path) if detail_path.exists() else pd.DataFrame()

st.subheader("Plain-English status")
actual_rows = 0
sim_rows = 0
if not detail.empty and "mode" in detail.columns:
    actual_rows = int((detail["mode"] == "LIVE_SCANNER_PAPER").sum())
    sim_rows = int((detail["mode"] == "REPLAY_SIMULATED_PAPER").sum())

c1, c2, c3, c4 = st.columns(4)
c1.metric("Actual scanner paper trades", actual_rows)
c2.metric("Adaptive simulated trades", sim_rows)
c3.metric("Total visible rows", len(detail))
c4.metric("DB present", "YES" if DB_PATH.exists() else "NO")

if actual_rows == 0 and sim_rows > 0:
    st.warning("The old scanner paper-trade path is not producing active-session trades, but adaptive replay simulation is producing trade evidence. This suggests the intelligence layer is ahead of the live paper execution wiring.")
elif actual_rows > 0:
    st.success("Actual scanner paper trades are visible. We can now compare live paper activity against adaptive simulated expectancy.")
elif sim_rows == 0:
    st.info("No visible paper trades yet. Run the scanner and/or rebuild v14.5-v14.8 research outputs.")

st.divider()

st.subheader("Active paper session")
if sessions.empty:
    st.info("No paper_sessions table found. This is not fatal for replay-simulated research, but scanner session tracking should be repaired before trusting active-session figures.")
else:
    active = sessions[sessions["active"] == 1].copy()
    if active.empty:
        st.error("No active paper session found.")
    else:
        active_row = active.iloc[0]
        active_id = int(active_row["id"])
        active_trades = db_trades[db_trades["session_id"].fillna(-1).astype(int) == active_id].copy() if not db_trades.empty and "session_id" in db_trades.columns else pd.DataFrame()
        pnl_col = "actual_net_profit" if "actual_net_profit" in active_trades.columns else None
        if not active_trades.empty and "actual_result" in active_trades.columns:
            closed = active_trades[active_trades["actual_result"].astype(str).str.upper() != "OPEN"].copy()
            open_trades = active_trades[active_trades["actual_result"].astype(str).str.upper() == "OPEN"].copy()
        else:
            closed = pd.DataFrame()
            open_trades = pd.DataFrame()
        pnl = float(pd.to_numeric(closed[pnl_col], errors="coerce").fillna(0).sum()) if pnl_col and not closed.empty else 0.0
        starting_bank = float(active_row["starting_bank"])
        wins = int((pd.to_numeric(closed[pnl_col], errors="coerce").fillna(0) > 0).sum()) if pnl_col and not closed.empty else 0
        closed_count = len(closed)
        strike_rate = round(wins / closed_count * 100, 1) if closed_count else 0.0
        a, b, c, d = st.columns(4)
        a.metric("Active session", active_row["session_name"])
        b.metric("Starting bank", money(starting_bank))
        c.metric("Current balance", money(starting_bank + pnl))
        d.metric("Session P/L", money(pnl))
        e, f, g, h = st.columns(4)
        e.metric("Session trades", len(active_trades))
        f.metric("Open", len(open_trades))
        g.metric("Closed", closed_count)
        h.metric("Strike rate", f"{strike_rate}%")

st.divider()

st.subheader("Best visible paper strategies")
if summary.empty:
    st.warning("No summary rows found yet.")
else:
    top = summary.sort_values("profit", ascending=False).head(10)
    st.dataframe(top, use_container_width=True, hide_index=True)

st.divider()

tab1, tab2, tab3, tab4 = st.tabs(["Conclusions", "All sessions", "Visible trade detail", "Diagnostics"])

with tab1:
    st.markdown("""
### What to take from this screen

1. **Actual scanner paper trades** show what the live scanner loop has really opened in the database.
2. **Adaptive simulated trades** show what the intelligence layer believes would have been worth trading from replay/confidence data.
3. If simulated trades are profitable but actual scanner trades are zero, the next job is not more prediction theory. It is **wiring adaptive intelligence into live paper execution**.
4. This dashboard does not place real bets and does not enable Betfair exchange execution.
""")

with tab2:
    if sessions.empty:
        st.info("No sessions to display.")
    else:
        st.dataframe(sessions, use_container_width=True, hide_index=True)

with tab3:
    if detail.empty:
        st.info("No detail rows to display.")
    else:
        preferred = ["source", "mode", "strategy", "result", "profit", "stake", "confidence_score", "behavioural_archetype", "market_regime", "event_name", "runner_name", "opened_time_utc"]
        cols = [c for c in preferred if c in detail.columns]
        st.dataframe(detail[cols].sort_values("profit", ascending=False) if "profit" in cols else detail[cols], use_container_width=True, hide_index=True)

with tab4:
    status_path = EXPORTS / "paper_trade_visibility_status_v14_9.json"
    if status_path.exists():
        st.json(json.loads(status_path.read_text(encoding="utf-8")))
    st.write("Expected files checked:")
    for p in [ROOT / "adaptive_live_paper_trades_v14_6.csv", ROOT / "adaptive_execution_detail_v14_8.csv", ROOT / "adaptive_paper_strategy_backtest_detail_v14_5.csv", DB_PATH]:
        st.write(f"{'✅' if p.exists() else '❌'} {p.name}")
