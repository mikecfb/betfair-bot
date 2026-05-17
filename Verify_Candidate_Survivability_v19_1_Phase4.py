from __future__ import annotations

import ast
import json
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path.cwd()
VERIFY_ROOT = ROOT / "Core" / "State" / "v19_1_phase4_verify"
VERIFY_DB = VERIFY_ROOT / "sample_candidate_survivability_verify.db"

REQUIRED = [
    "Engines/candidate_survivability_v19_1.py",
    "betfair_edge_bot.py",
    "strategy_config.json",
]
FORBIDDEN = ["placeOrders", "cancelOrders", "replaceOrders", "send_order"]


def create_sample_db(path: Path) -> None:
    VERIFY_ROOT.mkdir(parents=True, exist_ok=True)
    if path.exists() and VERIFY_ROOT in path.parents:
        path.unlink()
    conn = sqlite3.connect(str(path))
    conn.execute("""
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
    """)
    base = datetime.now(timezone.utc) - timedelta(minutes=20)
    rows = []
    for i in range(8):
        t = base + timedelta(minutes=i * 3)
        rows.append((t.isoformat(), "1.TEST", "GB", "UK_IE", "Verify Race", "1m Hcap", (base+timedelta(minutes=45)).isoformat(), 45-i*3, 101, "Emerging Runner", 6.8 - i*0.12, 7.0 - i*0.12, 2 if i < 4 else 1, 10+i*5, 12+i*3, 800+i*1200))
        rows.append((t.isoformat(), "1.TEST", "GB", "UK_IE", "Verify Race", "1m Hcap", (base+timedelta(minutes=45)).isoformat(), 45-i*3, 102, "Noisy Runner", 14.0 + i*0.2, 22.0 + i*0.2, 12, 1, 1, 100+i*20))
    conn.executemany("""
        INSERT INTO price_snapshots (
            scan_time_utc, market_id, market_country, market_region, event_name, market_name,
            start_time_utc, minutes_to_start, selection_id, runner_name, best_back, best_lay,
            spread_ticks, back_size, lay_size, total_matched
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, rows)
    conn.commit()
    conn.close()


def main() -> None:
    for rel in REQUIRED:
        if not Path(rel).exists():
            raise SystemExit(f"Verification FAIL: missing {rel}")
    for rel in REQUIRED:
        if rel.endswith(".py"):
            ast.parse(Path(rel).read_text(encoding="utf-8"))
    text = "\n".join(Path(rel).read_text(encoding="utf-8", errors="ignore") for rel in REQUIRED if rel.endswith(".py"))
    for forbidden in FORBIDDEN:
        if forbidden in text:
            raise SystemExit(f"Verification FAIL: forbidden order/API pattern found: {forbidden}")

    create_sample_db(VERIFY_DB)
    script = (
        "from pathlib import Path\n"
        "from Engines.candidate_survivability_v19_1 import run_candidate_survivability\n"
        f"status = run_candidate_survivability(root=Path(r'{VERIFY_ROOT}'), db_path=Path(r'{VERIFY_DB}'))\n"
        "assert status['safety']['research_only'] is True\n"
        "assert status['safety']['places_orders'] is False\n"
        "assert status['rows_scored'] >= 1\n"
        "assert status['survivability_candidates'] >= 1\n"
        "print('isolated phase4 status ok')\n"
    )
    subprocess.run([sys.executable, "-c", script], check=True)
    expected = [
        VERIFY_ROOT / "Exports" / "CandidateSurvivability_v19_1" / "candidate_survivability_status_v19_1.json",
        VERIFY_ROOT / "Exports" / "CandidateSurvivability_v19_1" / "candidate_survivability_states_v19_1.csv",
        VERIFY_ROOT / "Exports" / "CandidateSurvivability_v19_1" / "candidate_filter_analysis_v19_1.json",
        VERIFY_ROOT / "Exports" / "CandidateSurvivability_v19_1" / "candidate_survivability_events_v19_1.csv",
    ]
    for path in expected:
        if not path.exists():
            raise SystemExit(f"Verification FAIL: expected output missing {path}")
    status = json.loads(expected[0].read_text(encoding="utf-8"))
    if not status.get("safety", {}).get("research_only"):
        raise SystemExit("Verification FAIL: status not research-only")
    print("Verification PASS: v19.1 Phase 4 candidate survivability generated progressive research-only states in an isolated test root.")


if __name__ == "__main__":
    main()
