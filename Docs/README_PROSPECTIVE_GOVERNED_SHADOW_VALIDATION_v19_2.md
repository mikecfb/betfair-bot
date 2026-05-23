# Prospective Governed Shadow Validation & Settlement Intelligence v19.2

## Purpose

This phase is a research-only validation layer. It does **not** discover new edges and it does **not** place bets. It starts a forward evidence trail for the promising UK/IE governed profiles:

- BALANCED
- STRICT

Both tracks focus on `TIGHT_SPREAD_PERSISTENCE` under stronger execution/fill requirements.

## Why this phase exists

The v19.1 evaluation found that the broad live-shadow baseline was materially negative, while tight governed profiles looked promising in retrospective/counterfactual analysis. That is not enough. This phase separates:

- retrospective governed interpretation
- prospective governed observation
- resolved settlement outcomes
- unresolved conservative losses
- AUS hostility/research-only evidence

## Files added

```text
Engines/prospective_governed_shadow_validation_v19_2.py
run_prospective_governed_shadow_validation_v19_2.py
Verify_Prospective_Governed_Shadow_Validation_v19_2.py
Dashboards/prospective_governed_shadow_dashboard_v19_2.py
Dashboards/settlement_intelligence_dashboard_v19_2.py
Dashboards/region_hostility_dashboard_v19_2.py
Launch_Prospective_Governed_Shadow_Validation_v19_2.bat
Launch_Prospective_Governed_Shadow_Dashboard_v19_2.bat
Launch_Settlement_Intelligence_Dashboard_v19_2.bat
Launch_Region_Hostility_Dashboard_v19_2.bat
Docs/README_PROSPECTIVE_GOVERNED_SHADOW_VALIDATION_v19_2.md
```

## Exports created

```text
Exports/ProspectiveGovernedShadowValidation_v19_2/
Exports/SettlementIntelligence_v19_2/
Exports/RegionHostilityResearch_v19_2/
```

## Launch order

From project root:

```powershell
python Verify_Prospective_Governed_Shadow_Validation_v19_2.py
python run_prospective_governed_shadow_validation_v19_2.py --once
```

Dashboards:

```powershell
streamlit run Dashboards/prospective_governed_shadow_dashboard_v19_2.py --server.port 8528
streamlit run Dashboards/settlement_intelligence_dashboard_v19_2.py --server.port 8529
streamlit run Dashboards/region_hostility_dashboard_v19_2.py --server.port 8530
```

## Important interpretation warning

On the first run, existing ledger rows may be used to initialise the state file. These rows are labelled:

```text
INITIAL_BOOTSTRAP_NOT_FORWARD_PROOF
```

That is not clean prospective proof. True prospective evidence begins after installation, when newly seen trade IDs are processed in later runs.

## Confidence labels

The engine classifies evidence as:

- TOO EARLY
- WATCH
- EMERGING
- PROMISING
- STRUCTURALLY CREDIBLE

Confidence depends on observation duration, closed prospective trade count, settlement resolution rate, drawdown, execution realism, and governance consistency. It does **not** depend on raw profit alone.

## Safety

This phase is additive and read-only against existing input exports. It does not:

- place bets
- call Betfair order APIs
- mutate scanner logic
- mutate cadence logic
- mutate strategy_config.json
- alter database schema
- write production trade tables

## Known limitations

- It cannot create true historical prospective evidence. That would be sorcery, and even spreadsheets have standards.
- Settlement interpretation depends on winner/result feed quality.
- AUS remains discovery-only until hostility and fill quality materially improve.
- This phase validates evidence; it does not promote the platform to live trading.

## Rollback

Delete these files and folders only:

```text
Engines/prospective_governed_shadow_validation_v19_2.py
run_prospective_governed_shadow_validation_v19_2.py
Verify_Prospective_Governed_Shadow_Validation_v19_2.py
Dashboards/prospective_governed_shadow_dashboard_v19_2.py
Dashboards/settlement_intelligence_dashboard_v19_2.py
Dashboards/region_hostility_dashboard_v19_2.py
Launch_Prospective_Governed_Shadow_Validation_v19_2.bat
Launch_Prospective_Governed_Shadow_Dashboard_v19_2.bat
Launch_Settlement_Intelligence_Dashboard_v19_2.bat
Launch_Region_Hostility_Dashboard_v19_2.bat
Docs/README_PROSPECTIVE_GOVERNED_SHADOW_VALIDATION_v19_2.md
Exports/ProspectiveGovernedShadowValidation_v19_2/
Exports/SettlementIntelligence_v19_2/
Exports/RegionHostilityResearch_v19_2/
```
