# v19.1 Hotlist Performance & Scanner Stability Patch

Surgical patch only: timetable caching, cadence-state reuse, SQLite query reduction, bounded refresh governance.

Install into `C:\Users\mikec\betfair-bot`.

Validate:
```powershell
python Verify_Hotlist_Stability_v19_1.py
```

Benchmark:
```powershell
python run_hotlist_stability_benchmark_v19_1.py
```

Telemetry:
```text
Exports\HotlistStability_v19_1\hotlist_cache_status_v19_1.json
Exports\HotlistStability_v19_1\cache_refresh_events_v19_1.csv
Exports\HotlistStability_v19_1\scanner_timing_diagnostics_v19_1.csv
Exports\HotlistStability_v19_1\timetable_rebuild_metrics_v19_1.csv
Exports\HotlistStability_v19_1\cadence_query_timing_v19_1.csv
Exports\HotlistStability_v19_1\cache_hit_statistics_v19_1.json
```

Rollback:
```powershell
git restore Engines\hotlist_scanner_intelligence_v16_3.py strategy_config.json
```
