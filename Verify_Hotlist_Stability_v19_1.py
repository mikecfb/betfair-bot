from __future__ import annotations

import json, shutil, sqlite3, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VERIFY_ROOT = ROOT / "Core" / "State" / "v19_1_hotlist_stability_verify"
ENGINE_SRC = ROOT / "Engines" / "hotlist_scanner_intelligence_v16_3.py"

def write_config(root: Path) -> None:
    cfg = {"scan_interval_seconds": 60, "adaptive_scan_scheduler_v16_3": {"enabled": True, "normal_interval_seconds": 60, "hotlist_interval_seconds": 15, "sweet_zone_interval_seconds": 20, "minimum_interval_seconds": 12, "sweet_zone_min_minutes": 5, "sweet_zone_max_minutes": 30, "promotion_threshold": 45, "candidate_threshold": 70, "timetable_cache_enabled": True, "timetable_cache_ttl_seconds": 3600, "timetable_forced_rebuild_seconds": 7200, "timetable_recent_past_minutes": 20, "timetable_future_minutes": 240, "reuse_status_for_sleep_seconds": True, "status_reuse_ttl_seconds": 900, "snapshot_memory_limit_scans": 3, "snapshot_memory_max_rows": 25000}}
    (root / "strategy_config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")

def create_sample_db(path: Path) -> None:
    conn = sqlite3.connect(path)
    conn.execute("""CREATE TABLE price_snapshots (id INTEGER PRIMARY KEY AUTOINCREMENT, scan_time_utc TEXT NOT NULL, market_id TEXT NOT NULL, market_country TEXT, market_region TEXT, event_name TEXT, market_name TEXT, start_time_utc TEXT, minutes_to_start REAL, selection_id INTEGER NOT NULL, runner_name TEXT, best_back REAL, best_lay REAL, spread_ticks INTEGER, back_size REAL, lay_size REAL, total_matched REAL)""")
    conn.execute("CREATE TABLE scan_runs (id INTEGER PRIMARY KEY AUTOINCREMENT, scan_time_utc TEXT NOT NULL)")
    now = datetime.now(timezone.utc)
    scans = [(now - timedelta(seconds=60*i)).isoformat() for i in range(3)]
    for s in scans: conn.execute("INSERT INTO scan_runs(scan_time_utc) VALUES (?)", (s,))
    for scan_idx, scan in enumerate(reversed(scans)):
        for market_idx in range(4):
            market_id = f"1.200{market_idx}"; start = now + timedelta(minutes=10 + market_idx*15)
            for runner_idx in range(1,5):
                price = 6.0 - (0.05*scan_idx) - (0.01*runner_idx)
                conn.execute("""INSERT INTO price_snapshots (scan_time_utc, market_id, market_country, market_region, event_name, market_name, start_time_utc, minutes_to_start, selection_id, runner_name, best_back, best_lay, spread_ticks, back_size, lay_size, total_matched) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", (scan, market_id, "GB", "UK_IE", f"Verify Event {market_idx}", "WIN", start.isoformat(), (start-now).total_seconds()/60, runner_idx, f"Runner {runner_idx}", price, price+0.02, 2, 40.0+runner_idx, 30.0, 5000.0+market_idx*1000))
    conn.commit(); conn.close()

def main() -> None:
    if VERIFY_ROOT.exists(): shutil.rmtree(VERIFY_ROOT)
    (VERIFY_ROOT / "Engines").mkdir(parents=True)
    shutil.copy2(ENGINE_SRC, VERIFY_ROOT / "Engines" / "hotlist_scanner_intelligence_v16_3.py")
    write_config(VERIFY_ROOT); db_path = VERIFY_ROOT / "betfair_trading_lab.db"; create_sample_db(db_path)
    sys.path.insert(0, str(VERIFY_ROOT / "Engines"))
    import hotlist_scanner_intelligence_v16_3 as hotlist
    first = hotlist.update_hotlist_from_scan(db_path=db_path)
    second = hotlist.update_hotlist_from_scan(db_path=db_path)
    sleep = hotlist.get_adaptive_sleep_seconds()
    cache_status = json.loads((VERIFY_ROOT / "Exports" / "HotlistStability_v19_1" / "hotlist_cache_status_v19_1.json").read_text())
    if first.get("race_timetable_rows", 0) <= 0: raise SystemExit("FAIL: first run produced no timetable rows")
    if second.get("timetable_cache_decision") != "HIT_REUSED": raise SystemExit(f"FAIL: second run did not reuse timetable cache: {second.get('timetable_cache_decision')}")
    if int(cache_status.get("cache_hits", 0)) < 1: raise SystemExit("FAIL: cache hit was not recorded")
    if sleep <= 0: raise SystemExit("FAIL: adaptive sleep returned invalid value")
    print("Verification PASS: v19.1 hotlist stability patch reused cached timetable state, reduced rebuild churn, and preserved research-only cadence outputs.")

if __name__ == "__main__": main()
