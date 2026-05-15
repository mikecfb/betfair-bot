# AUS development roadmap

1. Keep direct scanner running until supervisor lock/PID tracking is repaired.
2. Run AUS Region Lab daily after overnight collection.
3. Inspect `aus_readiness_report_v16_7.json` first.
4. If readiness stays closed because 30s/60s label coverage is weak, build replay-grade persistent snapshot storage.
5. If readiness improves, perform offline walk-forward testing before paper trading.
6. Only after offline walk-forward survives commission/slippage, build AUS-only paper-trading module with hard safety locks.

## Next engineering upgrade after this package

Persistent replay-grade snapshot storage:

- market_id
- selection_id
- scan_time_utc
- seconds_to_start
- best_back / best_lay
- available back/lay sizes
- total matched
- runner rank
- market region
- race/event metadata

This becomes the project's market tape.
