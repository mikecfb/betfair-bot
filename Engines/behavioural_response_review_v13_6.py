from pathlib import Path
import sys
import sqlite3
import pandas as pd
from datetime import datetime, timezone


ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from schema_safe import safe_read_csv, safe_numeric, ensure_columns

DB_PATH = ROOT / "betfair_trading_lab.db"
OUTPUT_CSV = ROOT / "behavioural_response_review_v13_6.csv"
SESSION_OUTPUT_CSV = ROOT / "behavioural_response_by_session_v13_6.csv"

TARGET_STATES = [
    "CLEAN_CONTINUATION",
    "ELITE_CONTINUATION",
    "NO_RELIEF_TRAP",
    "HEAVY_NO_RELIEF_COLLAPSE",
    "SPREAD_SHOCK_RISK",
    "LIQUIDITY_FADE_RISK",
    "STABLE_POSITIVE_RESPONSE",
    "EARLY_ADVERSE_PRESSURE",
    "NEUTRAL_UNRESOLVED",
]

POSSIBLE_INPUTS = [
    ROOT / "behavioural_response_simulation_v13_5.csv",
    ROOT / "behaviour_response_simulation_v13_5.csv",
    ROOT / "behaviour_state_events.csv",
    ROOT / "paper_trades.csv",
]


def table_exists(conn, table_name):
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone()
    return row is not None


def load_from_csv():
    for path in POSSIBLE_INPUTS:
        if path.exists():
            df = safe_read_csv(path)
            if not df.empty:
                df["source_file"] = path.name
                return df
    return pd.DataFrame()


def load_from_db():
    if not DB_PATH.exists():
        return pd.DataFrame()

    try:
        conn = sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)
        if not table_exists(conn, "paper_trades"):
            conn.close()
            return pd.DataFrame()

        cols = pd.read_sql_query("PRAGMA table_info(paper_trades)", conn)["name"].tolist()

        wanted = ["id", "session_id", "actual_net_profit", "actual_result"]
        possible_state_cols = [
            "behaviour_state",
            "behavior_state",
            "state",
            "classified_state",
            "market_state",
        ]

        selected = [c for c in wanted if c in cols]
        selected += [c for c in possible_state_cols if c in cols]

        if not selected:
            conn.close()
            return pd.DataFrame()

        query = f"SELECT {', '.join(selected)} FROM paper_trades"
        df = pd.read_sql_query(query, conn)
        conn.close()
        df["source_file"] = "betfair_trading_lab.db:paper_trades"
        return df
    except Exception:
        return pd.DataFrame()


def normalise_columns(df):
    if "behaviour_state" not in df.columns:
        for alt in ["behavior_state", "state", "classified_state", "market_state"]:
            if alt in df.columns:
                df["behaviour_state"] = df[alt]
                break

    ensure_columns(df, ["behaviour_state", "actual_net_profit", "session_id", "actual_result"])
    df = safe_numeric(df, "actual_net_profit", default=0.0)
    df["behaviour_state"] = df["behaviour_state"].fillna("UNKNOWN").astype(str).str.upper().str.strip()
    df["session_id"] = df["session_id"].fillna("UNKNOWN")
    return df


def summarise(df, group_cols):
    rows = []
    generated = datetime.now(timezone.utc).isoformat()

    if df.empty:
        return pd.DataFrame()

    grouped = df.groupby(group_cols, dropna=False)

    for keys, subset in grouped:
        if not isinstance(keys, tuple):
            keys = (keys,)

        trades = len(subset)
        pnl = float(subset["actual_net_profit"].sum()) if trades else 0.0
        winners = int((subset["actual_net_profit"] > 0).sum()) if trades else 0
        losers = int((subset["actual_net_profit"] < 0).sum()) if trades else 0
        strike_rate = round((winners / trades) * 100, 2) if trades else 0.0
        avg_profit = round(pnl / trades, 4) if trades else 0.0

        row = {col: val for col, val in zip(group_cols, keys)}
        row.update({
            "trades": trades,
            "winners": winners,
            "losers": losers,
            "net_profit": round(pnl, 2),
            "avg_profit_per_trade": avg_profit,
            "strike_rate": strike_rate,
            "generated_utc": generated,
        })
        rows.append(row)

    return pd.DataFrame(rows).sort_values(group_cols).reset_index(drop=True)


def run_review():
    df = load_from_csv()
    if df.empty:
        df = load_from_db()

    if df.empty:
        print("No behavioural response or paper trade data found.")
        pd.DataFrame([{
            "behaviour_state": "NO_DATA",
            "trades": 0,
            "winners": 0,
            "losers": 0,
            "net_profit": 0,
            "avg_profit_per_trade": 0,
            "strike_rate": 0,
            "generated_utc": datetime.now(timezone.utc).isoformat(),
        }]).to_csv(OUTPUT_CSV, index=False)
        return

    df = normalise_columns(df)

    state_summary = summarise(df, ["behaviour_state"])
    existing_states = set(state_summary["behaviour_state"].astype(str)) if not state_summary.empty else set()

    missing_rows = []
    for state in TARGET_STATES:
        if state not in existing_states:
            missing_rows.append({
                "behaviour_state": state,
                "trades": 0,
                "winners": 0,
                "losers": 0,
                "net_profit": 0.0,
                "avg_profit_per_trade": 0.0,
                "strike_rate": 0.0,
                "generated_utc": datetime.now(timezone.utc).isoformat(),
            })

    if missing_rows:
        state_summary = pd.concat([state_summary, pd.DataFrame(missing_rows)], ignore_index=True)

    state_summary["strategic_note"] = state_summary["behaviour_state"].map({
        "CLEAN_CONTINUATION": "Known positive expectancy candidate state; monitor by session.",
        "ELITE_CONTINUATION": "Potential highest-quality continuation state; requires more volume.",
        "HEAVY_NO_RELIEF_COLLAPSE": "Known danger/failure state; should remain research-warning only.",
        "SPREAD_SHOCK_RISK": "Known profitability drag; monitor frequency and damage.",
        "LIQUIDITY_FADE_RISK": "Liquidity deterioration warning state.",
        "NO_RELIEF_TRAP": "Possible false-positive continuation trap.",
        "STABLE_POSITIVE_RESPONSE": "Potentially constructive response state.",
        "EARLY_ADVERSE_PRESSURE": "Early weakness warning state.",
        "NEUTRAL_UNRESOLVED": "No strong behavioural conclusion yet.",
    }).fillna("Observed state outside current v13.4/v13.5 target list.")

    state_summary.to_csv(OUTPUT_CSV, index=False)

    if "session_id" in df.columns:
        by_session = summarise(df, ["session_id", "behaviour_state"])
        by_session.to_csv(SESSION_OUTPUT_CSV, index=False)

    print("\nBEHAVIOURAL RESPONSE REVIEW COMPLETE\n")
    print(state_summary)
    print(f"\nWritten: {OUTPUT_CSV}")
    if SESSION_OUTPUT_CSV.exists():
        print(f"Written: {SESSION_OUTPUT_CSV}")


if __name__ == "__main__":
    run_review()
