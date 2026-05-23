# Selectivity & Governance Refinement Engine v19.1

## Purpose

This phase tests whether the live-shadow platform becomes stronger when it becomes more selective.

It reads the existing `Exports/LiveShadowPaperTrader_v19_1/` outputs and models stricter governance profiles:

- `BASELINE` - actual live-shadow record
- `LOOSE` - small quality uplift
- `BALANCED` - survivability-oriented governance
- `STRICT` - high-selectivity risk control
- `ELITE_ONLY` - core survivor family only

The main question is:

> Would stricter selection have reduced the live-shadow loss, improved profitability, reduced drawdown, or improved family quality?

## Safety Position

This phase is research-only.

It does not:

- place live bets
- call Betfair APIs
- execute orders
- modify the scanner
- modify cadence
- modify `strategy_config.json`
- alter database schemas
- write to production trade tables
- mutate the existing paper trader

All outputs are isolated to:

```text
Exports/SelectivityGovernanceRefinement_v19_1/
```

## Files Installed

```text
Engines/selectivity_governance_refinement_v19_1.py
Dashboards/selectivity_governance_dashboard_v19_1.py
run_selectivity_governance_refinement_v19_1.py
Verify_Selectivity_Governance_Refinement_v19_1.py
Launch_Selectivity_Governance_Refinement_v19_1.bat
Launch_Selectivity_Governance_Dashboard_v19_1.bat
Docs/README_SELECTIVITY_GOVERNANCE_REFINEMENT_v19_1.md
TEST_RESULTS_SELECTIVITY_GOVERNANCE_REFINEMENT_v19_1.txt
```

## Launch Order

First run the Live Shadow Paper Trader so the baseline ledger exists:

```powershell
python run_live_shadow_paper_trader_v19_1.py --once
```

Then run this phase:

```powershell
python Verify_Selectivity_Governance_Refinement_v19_1.py
python run_selectivity_governance_refinement_v19_1.py --once
```

Dashboard:

```powershell
streamlit run Dashboards/selectivity_governance_dashboard_v19_1.py --server.port 8523
```

Or use:

```text
Launch_Selectivity_Governance_Refinement_v19_1.bat
Launch_Selectivity_Governance_Dashboard_v19_1.bat
```

## Outputs

```text
Exports/SelectivityGovernanceRefinement_v19_1/selectivity_profile_comparison_v19_1.csv
Exports/SelectivityGovernanceRefinement_v19_1/selectivity_filtered_trade_ledger_v19_1.csv
Exports/SelectivityGovernanceRefinement_v19_1/rejected_trade_reasons_v19_1.csv
Exports/SelectivityGovernanceRefinement_v19_1/family_selectivity_report_v19_1.csv
Exports/SelectivityGovernanceRefinement_v19_1/governance_profile_summary_v19_1.json
Exports/SelectivityGovernanceRefinement_v19_1/daily_selectivity_plain_english_report_v19_1.md
Exports/SelectivityGovernanceRefinement_v19_1/longitudinal_selectivity_progression_v19_1.csv
Exports/SelectivityGovernanceRefinement_v19_1/selectivity_governance_status_v19_1.json
```

## Interpretation Guide

### Good Signs

- `STRICT` or `BALANCED` improves P&L versus baseline
- drawdown improves materially
- trade count drops sharply
- `TIGHT_SPREAD_PERSISTENCE` remains the best family
- unclassified candidates are heavily rejected

### Warning Signs

- all profiles remain negative
- `ELITE_ONLY` allows no trades
- rejected trades include many profitable candidates
- drawdown remains severe despite trade reduction

### Strongest Result

The best possible result is not necessarily the highest number of trades.

The strongest result is:

```text
fewer trades + lower drawdown + better realistic P&L + better family mix
```

Boring, selective survival beats exciting collapse. Annoying, but markets are like that.

## Rollback

To remove this phase, delete only these additive files:

```text
Engines/selectivity_governance_refinement_v19_1.py
Dashboards/selectivity_governance_dashboard_v19_1.py
run_selectivity_governance_refinement_v19_1.py
Verify_Selectivity_Governance_Refinement_v19_1.py
Launch_Selectivity_Governance_Refinement_v19_1.bat
Launch_Selectivity_Governance_Dashboard_v19_1.bat
Docs/README_SELECTIVITY_GOVERNANCE_REFINEMENT_v19_1.md
Exports/SelectivityGovernanceRefinement_v19_1/
```

Do not delete any live-shadow, scanner, DB, config, or certificate files.

## Known Limitations

- The phase depends on the live-shadow ledger. If that ledger has no settled/closed trades, P&L comparison will be limited.
- Winner status cannot be inferred unless the upstream live-shadow phase has a reliable results feed/export.
- This is a modelling layer, not an operational control layer.
- It does not yet learn thresholds automatically. That should wait until several days of live-shadow evidence exist.

## Recommended Next Research Step

Run this daily after the Live Shadow Paper Trader and observe which profile wins repeatedly.

Do not promote a stricter profile after one sample. Require a rolling evidence window, preferably at least 7-14 daily runs.
