import sqlite3
import pandas as pd
from pathlib import Path

db = Path("betfair_trading_lab.db")
print("DB exists:", db.exists(), "size:", db.stat().st_size if db.exists() else 0)

conn = sqlite3.connect(db)

print("\nLatest scan_runs:")
try:
    print(pd.read_sql_query("""
    SELECT id, scan_time_utc, markets_found, runners_seen, candidates_found, paper_trades_opened, regions_found_json
    FROM scan_runs
    ORDER BY id DESC
    LIMIT 10
    """, conn).to_string(index=False))
except Exception as e:
    print("scan_runs query failed:", e)

print("\nLatest price snapshots:")
try:
    print(pd.read_sql_query("""
    SELECT scan_time_utc, COUNT(*) AS rows, COUNT(DISTINCT market_id) AS markets
    FROM price_snapshots
    GROUP BY scan_time_utc
    ORDER BY scan_time_utc DESC
    LIMIT 10
    """, conn).to_string(index=False))
except Exception as e:
    print("price_snapshots query failed:", e)

conn.close()
