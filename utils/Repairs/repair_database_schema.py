from __future__ import annotations

import sqlite3
from pathlib import Path

DB_FILENAME = "betfair_trading_lab.db"

SCHEMA_PATCHES = {
    "candidates": [
        ("strategy_name", "TEXT"),
        ("adaptive_window", "TEXT"),
        ("adaptive_odds_band", "TEXT"),
        ("edge_score", "REAL"),
        ("event_name", "TEXT"),
        ("market_name", "TEXT"),
        ("start_time_utc", "TEXT"),
        ("minutes_to_start", "REAL"),
        ("runner_name", "TEXT"),
        ("best_back", "REAL"),
        ("best_lay", "REAL"),
        ("spread_ticks", "INTEGER"),
        ("previous_best_back", "REAL"),
        ("price_direction", "TEXT"),
        ("momentum_ticks", "REAL"),
        ("spread_percent", "REAL"),
        ("back_size", "REAL"),
        ("lay_size", "REAL"),
        ("total_matched", "REAL"),
        ("projected_exit_price", "REAL"),
        ("stop_loss_price", "REAL"),
        ("stake", "REAL"),
        ("hedge_lay_stake", "REAL"),
        ("net_if_hedged", "REAL"),
        ("fill_score", "REAL"),
        ("news_sentiment", "REAL"),
        ("ml_score", "REAL"),
        ("status", "TEXT"),
        ("notes", "TEXT"),
    ],
    "paper_trades": [
        ("strategy_name", "TEXT"),
        ("edge_score", "REAL"),
    ],
    "scan_runs": [
        ("strategy_name", "TEXT"),
        ("adaptive_window", "TEXT"),
        ("adaptive_odds_band", "TEXT"),
        ("min_edge_score", "REAL"),
        ("active_config_json", "TEXT"),
    ],
}


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    ).fetchone()
    return row is not None


def existing_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def main() -> None:
    if not Path(DB_FILENAME).exists():
        raise SystemExit(f"Database not found: {DB_FILENAME}")

    conn = sqlite3.connect(DB_FILENAME, timeout=20, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=20000")

    added = []
    for table, columns in SCHEMA_PATCHES.items():
        if not table_exists(conn, table):
            print(f"Skipping {table}: table does not exist yet")
            continue
        have = existing_columns(conn, table)
        for column, col_type in columns:
            if column not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")
                added.append(f"{table}.{column} {col_type}")

    conn.commit()
    conn.close()

    if added:
        print("Added missing columns:")
        for item in added:
            print(" -", item)
    else:
        print("Schema already had all required columns. Nothing to add.")


if __name__ == "__main__":
    main()
