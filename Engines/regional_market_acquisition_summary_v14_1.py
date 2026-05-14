from pathlib import Path
from datetime import datetime, timezone, timedelta
import sqlite3
import json
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "betfair_trading_lab.db"
OUTPUT = ROOT / "regional_market_acquisition_summary_v14_1.csv"
EXPORTS_OUTPUT = ROOT / "Exports" / "regional_market_acquisition_summary_v14_1.csv"

def connect():
    return sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)

def table_exists(conn, table):
    row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    return row is not None

def column_exists(conn, table, column):
    if not table_exists(conn, table):
        return False
    return column in [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]

def summarise_table(conn, table, time_col):
    if not table_exists(conn, table) or not column_exists(conn, table, "market_region"):
        return pd.DataFrame()
    if not column_exists(conn, table, time_col):
        return pd.DataFrame()

    cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    country_expr = "COALESCE(market_country, 'UNKNOWN')" if column_exists(conn, table, "market_country") else "'UNKNOWN'"

    query = f"""
    SELECT
        COALESCE(market_region, 'UNKNOWN') AS market_region,
        {country_expr} AS market_country,
        COUNT(*) AS rows_24h,
        COUNT(DISTINCT market_id) AS markets_24h,
        MIN({time_col}) AS first_seen_utc,
        MAX({time_col}) AS last_seen_utc
    FROM {table}
    WHERE {time_col} >= ?
    GROUP BY COALESCE(market_region, 'UNKNOWN'), {country_expr}
    ORDER BY rows_24h DESC
    """
    df = pd.read_sql_query(query, conn, params=(cutoff,))
    if not df.empty:
        df.insert(0, "source_table", table)
    return df

def scan_run_regions(conn):
    if not table_exists(conn, "scan_runs") or not column_exists(conn, "scan_runs", "regions_found_json"):
        return pd.DataFrame()
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    rows = conn.execute("""
        SELECT scan_time_utc, regions_found_json
        FROM scan_runs
        WHERE scan_time_utc >= ?
        ORDER BY scan_time_utc DESC
    """, (cutoff,)).fetchall()

    counts = {}
    latest = {}
    for scan_time, payload in rows:
        try:
            data = json.loads(payload or "{}")
        except Exception:
            data = {}
        for region, count in data.items():
            counts[region] = counts.get(region, 0) + int(count or 0)
            latest[region] = max(latest.get(region, ""), scan_time or "")

    return pd.DataFrame([{
        "source_table": "scan_runs",
        "market_region": region,
        "market_country": "",
        "rows_24h": count,
        "markets_24h": "",
        "first_seen_utc": "",
        "last_seen_utc": latest.get(region, ""),
    } for region, count in counts.items()])

def main():
    generated = datetime.now(timezone.utc).isoformat()

    if not DB_PATH.exists():
        raise SystemExit(f"Database not found: {DB_PATH}")

    with connect() as conn:
        frames = [
            summarise_table(conn, "price_snapshots", "scan_time_utc"),
            summarise_table(conn, "candidates", "scan_time_utc"),
            summarise_table(conn, "paper_trades", "opened_time_utc"),
            scan_run_regions(conn),
        ]

    frames = [f for f in frames if f is not None and not f.empty]
    if frames:
        out = pd.concat(frames, ignore_index=True)
    else:
        out = pd.DataFrame([{
            "source_table": "none",
            "market_region": "UNKNOWN",
            "market_country": "UNKNOWN",
            "rows_24h": 0,
            "markets_24h": 0,
            "first_seen_utc": "",
            "last_seen_utc": "",
        }])

    out.insert(0, "generated_utc", generated)
    out.to_csv(OUTPUT, index=False)
    EXPORTS_OUTPUT.parent.mkdir(exist_ok=True)
    out.to_csv(EXPORTS_OUTPUT, index=False)

    print("\nREGIONAL MARKET ACQUISITION SUMMARY v14.1.3\n")
    print(out.to_string(index=False))
    print(f"\nWritten: {OUTPUT}")
    print(f"Written: {EXPORTS_OUTPUT}")

if __name__ == "__main__":
    main()
