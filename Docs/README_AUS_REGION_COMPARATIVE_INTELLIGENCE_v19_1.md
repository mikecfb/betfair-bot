# AUS Region Research Expansion & Cross-Region Comparative Intelligence v19.1

## Purpose

This phase compares AUS against UK/IRE as a separate research regime. It does **not** assume that UK/IRE behavioural conclusions transfer to AUS.

The engine reads existing export outputs from:

- `Exports/LiveShadowPaperTrader_v19_1/`
- `Exports/SelectivityGovernanceRefinement_v19_1/`
- `Exports/CandidateSurvivability_v19_1/`

It writes only to:

- `Exports/AUSRegionComparativeIntelligence_v19_1/`

## Safety Position

Research-only.

It does not:

- place bets
- call Betfair API
- modify scanner logic
- modify cadence logic
- mutate `strategy_config.json`
- alter database schema
- write production trade tables

## Files Added

- `Engines/aus_region_comparative_intelligence_v19_1.py`
- `Dashboards/aus_region_comparative_dashboard_v19_1.py`
- `run_aus_region_comparative_intelligence_v19_1.py`
- `Launch_AUS_Region_Comparative_Intelligence_v19_1.bat`
- `Verify_AUS_Region_Comparative_Intelligence_v19_1.py`
- `Docs/README_AUS_REGION_COMPARATIVE_INTELLIGENCE_v19_1.md`

## Launch Order

From project root:

```powershell
python Verify_AUS_Region_Comparative_Intelligence_v19_1.py
python run_aus_region_comparative_intelligence_v19_1.py --once
streamlit run Dashboards/aus_region_comparative_dashboard_v19_1.py --server.port 8524
```

Or use:

```powershell
Launch_AUS_Region_Comparative_Intelligence_v19_1.bat
```

## Outputs

- `region_candidate_summary_v19_1.csv`
- `region_trade_performance_v19_1.csv`
- `region_family_survivability_v19_1.csv`
- `region_selectivity_profile_comparison_v19_1.csv`
- `cross_region_governance_summary_v19_1.json`
- `aus_plain_english_research_report_v19_1.md`
- `longitudinal_region_progression_v19_1.csv`
- `region_operational_verdicts_v19_1.json`
- `region_profiled_trade_ledger_v19_1.csv`
- `region_rejected_trade_reasons_v19_1.csv`
- `aus_region_comparative_status_v19_1.json`

## Interpretation Guide

- AUS remains research-only unless it produces enough qualified, settled shadow trades under its own region governance.
- If `TIGHT_SPREAD_PERSISTENCE` survives across both UK/IRE and AUS, cross-region confidence improves.
- If AUS needs a different best profile than UK/IRE, do not merge governance.
- More trades are not automatically better. This phase measures transferability, not volume.

## Rollback

Delete only the added files and the export folder:

```text
Exports/AUSRegionComparativeIntelligence_v19_1/
```

No core runtime files are changed.

## Known Limitations

- Uses live-shadow/export data only.
- Winner status is limited by upstream result availability.
- Selectivity profile testing is counterfactual modelling, not confirmed exchange order filling.
