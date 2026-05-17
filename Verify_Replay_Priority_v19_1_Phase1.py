from __future__ import annotations

import ast
import json
import shutil
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

ROOT = Path.cwd()
REQUIRED = [
    "Engines/replay_priority_engine_v19_1.py",
    "run_replay_priority_v19_1.py",
    "Docs/README_REPLAY_PRIORITY_v19_1_PHASE1.md",
]
FORBIDDEN = [
    "placeOrders", "cancelOrders", "replaceOrders", "place_order", "send_order",
    "trading.betting.place", "trading.betting.cancel", "trading.betting.replace",
    "APIClient(", "listMarketBook(", "listMarketCatalogue(",
]
VERIFY_DIR = ROOT / "Core" / "State" / "v19_1_phase1_verify"
SAMPLE_DB = VERIFY_DIR / "sample_replay_priority_verify.db"


def fail(message: str) -> None:
    raise SystemExit(f"Verification FAIL: {message}")


def safe_remove_sqlite_files(path: Path) -> None:
    """Remove only verifier-owned SQLite files, never the live trading database."""
    allowed_parent = VERIFY_DIR.resolve()
    target_parent = path.parent.resolve()
    if target_parent != allowed_parent:
        fail(f"refusing to delete non-verifier DB path: {path}")
    for candidate in [path, Path(str(path) + "-wal"), Path(str(path) + "-shm")]:
        if candidate.exists():
            candidate.unlink()


def create_sample_db(path: Path) -> None:
    VERIFY_DIR.mkdir(parents=True, exist_ok=True)
    safe_remove_sqlite_files(path)
    conn = sqlite3.connect(str(path), timeout=30)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=30000")
        conn.execute(
            """
            CREATE TABLE price_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scan_time_utc TEXT NOT NULL,
                market_id TEXT NOT NULL,
                market_country TEXT,
                market_region TEXT,
                event_name TEXT,
                market_name TEXT,
                start_time_utc TEXT,
                minutes_to_start REAL,
                selection_id INTEGER NOT NULL,
                runner_name TEXT,
                best_back REAL,
                best_lay REAL,
                spread_ticks INTEGER,
                back_size REAL,
                lay_size REAL,
                total_matched REAL
            )
            """
        )
        now = datetime.now(timezone.utc)
        rows = []
        # Runner 101 should score highly: shortening, spread compression, liquidity growth, execution-window timing.
        for i, price in enumerate([5.8, 5.6, 5.3, 5.1]):
            rows.append((
                (now - timedelta(minutes=3 - i)).isoformat(),
                "1.234567", "GB", "UK_IE", "Sample Race", "Win Market",
                (now + timedelta(minutes=7)).isoformat(),
                10 - i,
                101,
                "Test Runner",
                price,
                price + 0.1,
                2 if i < 2 else 1,
                50 + i * 20,
                40 + i * 10,
                2000 + i * 1500,
            ))
        # Runner 202 should remain low priority.
        for i, price in enumerate([8.0, 8.2, 8.4, 8.6]):
            rows.append((
                (now - timedelta(minutes=3 - i)).isoformat(),
                "1.999999", "GB", "UK_IE", "Cold Race", "Win Market",
                (now + timedelta(minutes=80)).isoformat(),
                90 - i,
                202,
                "Cold Runner",
                price,
                price + 0.4,
                6,
                3,
                2,
                250,
            ))
        conn.executemany(
            """
            INSERT INTO price_snapshots (
                scan_time_utc, market_id, market_country, market_region, event_name, market_name,
                start_time_utc, minutes_to_start, selection_id, runner_name, best_back, best_lay,
                spread_ticks, back_size, lay_size, total_matched
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        conn.commit()
    finally:
        conn.close()


def main() -> None:
    for rel in REQUIRED:
        if not (ROOT / rel).exists():
            fail(f"missing {rel}")

    for rel in REQUIRED:
        if rel.endswith(".py"):
            ast.parse((ROOT / rel).read_text(encoding="utf-8"))

    text = "\n".join((ROOT / rel).read_text(encoding="utf-8", errors="ignore") for rel in REQUIRED if rel.endswith(".py"))
    for word in FORBIDDEN:
        if word in text:
            fail(f"forbidden live/API/order pattern found: {word}")

    create_sample_db(SAMPLE_DB)

    try:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from Engines.replay_priority_engine_v19_1 import run

        report = run(ROOT, db_path=SAMPLE_DB)
        out_dir = ROOT / "Exports" / "ReplayPriority_v19_1"
        required_outputs = [
            out_dir / "replay_priority_scores_v19_1.csv",
            out_dir / "replay_priority_market_summary_v19_1.csv",
            out_dir / "replay_priority_report_v19_1.json",
        ]
        for path in required_outputs:
            if not path.exists():
                fail(f"output missing {path}")

        report_path = out_dir / "replay_priority_report_v19_1.json"
        stored_report = json.loads(report_path.read_text(encoding="utf-8"))
        safety = stored_report.get("safety", {})
        if not safety.get("research_only") or safety.get("calls_betfair_api") or safety.get("places_orders"):
            fail("safety flags not research-only")
        if safety.get("modifies_database"):
            fail("report claims database mutation")

        if str(SAMPLE_DB) not in stored_report.get("inputs", {}).get("db_path", ""):
            fail("verification did not use isolated sample DB")

        scores = pd.read_csv(out_dir / "replay_priority_scores_v19_1.csv")
        if scores.empty or "replay_priority_score" not in scores.columns:
            fail("priority scores not generated")
        if "replay_priority_tier" not in scores.columns:
            fail("priority tier column missing")
        if float(scores["replay_priority_score"].max()) <= 0:
            fail("sample scoring did not produce a positive replay-priority score")

    finally:
        try:
            safe_remove_sqlite_files(SAMPLE_DB)
            if VERIFY_DIR.exists() and not any(VERIFY_DIR.iterdir()):
                VERIFY_DIR.rmdir()
        except Exception:
            # Cleanup failure should not hide the actual verification result.
            pass

    print("Verification PASS: v19.1 Phase 1 replay-priority scoring used an isolated sample DB and generated expected research-only outputs.")


if __name__ == "__main__":
    main()
