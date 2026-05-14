# Betfair Daily Research Report v13.1

Generated UTC: 2026-05-12T15:37:41.058208+00:00

## Platform Snapshot
- DB size: 279.61 MB
- Snapshots: 1073925
- Candidates: 1767
- Paper trades: 93
- Closed trades: 68
- Paper P/L: £-5.01

## Confidence Counts
- EMERGING: 14
- TOO_SMALL: 14

## Top Promising Findings
- stability_rule / composite_clean_or_elite: sample=31, avg_pnl=0.4635, confidence=EMERGING
- early_behaviour / EARLY_NO_RELIEF_DANGER: sample=30, avg_pnl=0.055, confidence=EMERGING
- composite_behaviour / CLEAN_CONTINUATION: sample=25, avg_pnl=0.5, confidence=TOO_SMALL
- composite_behaviour / ELITE_FAST_CLEAN: sample=6, avg_pnl=0.31, confidence=TOO_SMALL
- composite_behaviour / NOISE_OTHER: sample=4, avg_pnl=0.078, confidence=TOO_SMALL
- composite_behaviour / FALSE_POSITIVE_STOP_FIRST_AFTER_HEAT: sample=3, avg_pnl=0.027, confidence=TOO_SMALL

## Top Danger Findings
- composite_behaviour / HEATED_WINNER: sample=1, avg_pnl=-1.15, confidence=TOO_SMALL
- early_behaviour / EARLY_SPREAD_SHOCK_DANGER: sample=5, avg_pnl=-0.55, confidence=TOO_SMALL
- composite_behaviour / FALSE_POSITIVE_STOP_FIRST_NO_RELIEF: sample=46, avg_pnl=-0.405, confidence=EMERGING
- stability_rule / composite_false_positive_no_relief: sample=49, avg_pnl=-0.3784, confidence=EMERGING
- stability_rule / early_heavy_no_relief_or_spread_shock: sample=15, avg_pnl=-0.3667, confidence=TOO_SMALL
- early_behaviour / EARLY_HEAVY_NO_RELIEF_DANGER: sample=10, avg_pnl=-0.275, confidence=TOO_SMALL
- survival_scenario / scratch_no_relief_pressure_90s: sample=93, avg_pnl=-0.154, confidence=EMERGING
- stability_rule / entry_odds_3_to_6: sample=19, avg_pnl=-0.1242, confidence=TOO_SMALL

## Recommendations
- Keep scanner and paper execution unchanged while confidence remains mostly EMERGING or TOO_SMALL.
- Prioritise collecting more trades for composite clean/elite and false-positive/no-relief buckets.
- Review daily reports for consistency across days before promoting any rule into paper-trade management.
- Do not use live money from this report. The market remains indifferent to our enthusiasm.
