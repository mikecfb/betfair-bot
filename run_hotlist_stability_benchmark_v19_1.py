from __future__ import annotations
import json, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent
try:
    from Engines.hotlist_scanner_intelligence_v16_3 import update_hotlist_from_scan, get_adaptive_sleep_seconds
except Exception as exc:
    raise SystemExit(f"Unable to import hotlist scanner intelligence: {exc}")

def main():
    db = ROOT / "betfair_trading_lab.db"
    if not db.exists(): raise SystemExit("betfair_trading_lab.db not found. Run this from C:\\Users\\mikec\\betfair-bot after installing the patch.")
    results=[]
    for label in ["first_refresh", "cached_refresh", "sleep_reuse"]:
        started=time.perf_counter()
        if label=="sleep_reuse":
            value=get_adaptive_sleep_seconds(); status={"recommended_sleep_seconds": value}
        else:
            status=update_hotlist_from_scan(db_path=db)
        results.append({"label":label,"elapsed_seconds":round(time.perf_counter()-started,4),"cache_decision":status.get("timetable_cache_decision"),"recommended_sleep_seconds":status.get("recommended_sleep_seconds"),"hotlist_count":status.get("hotlist_count"),"race_timetable_rows":status.get("race_timetable_rows")})
    print(json.dumps({"tool":"Hotlist Stability Benchmark v19.1","mode":"RESEARCH_ONLY_NO_LIVE_BETTING","results":results,"outputs_folder":str(ROOT / "Exports" / "HotlistStability_v19_1")}, indent=2))
if __name__ == "__main__": main()
