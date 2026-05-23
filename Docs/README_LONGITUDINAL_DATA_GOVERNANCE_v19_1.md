# Longitudinal Data Governance & Baseline Intelligence v19.1

## Purpose

This phase improves truthfulness in the reporting layer. It prevents missing or incompatible baseline data from appearing as misleading values such as `£nan` or `-£nan`.

It is not a strategy phase. It does not tune thresholds, change selection rules, place bets, call Betfair, change the scanner, mutate cadence, edit `strategy_config.json`, or touch the database schema.

## Files added

```text
Engines/longitudinal_data_governance_v19_1.py
Dashboards/longitudinal_data_governance_dashboard_v19_1.py
Dashboards/portfolio_intelligence_centre_v19_1_data_safe.py
run_longitudinal_data_governance_v19_1.py
Verify_Longitudinal_Data_Governance_v19_1.py
Launch_Longitudinal_Data_Governance_v19_1.bat
Docs/README_LONGITUDINAL_DATA_GOVERNANCE_v19_1.md
TEST_RESULTS_LONGITUDINAL_DATA_GOVERNANCE_v19_1.txt
```

## Outputs

All outputs are isolated to:

```text
Exports/LongitudinalDataGovernance_v19_1/
```

The engine creates:

```text
data_governance_findings_v19_1.csv
baseline_inventory_v19_1.csv
comparison_validity_report_v19_1.csv
missing_value_audit_v19_1.csv
longitudinal_continuity_report_v19_1.csv
baseline_confidence_summary_v19_1.json
plain_english_data_governance_report_v19_1.md
longitudinal_data_governance_status_v19_1.json
```

## How to install

Extract the zip into:

```text
C:\Users\mikec\betfair-bot
```

## Verify

```powershell
python Verify_Longitudinal_Data_Governance_v19_1.py
```

## Run once

```powershell
python run_longitudinal_data_governance_v19_1.py --once
```

## Dashboard

```powershell
streamlit run Dashboards/longitudinal_data_governance_dashboard_v19_1.py --server.port 8527
```

## Companion Portfolio view

```powershell
streamlit run Dashboards/portfolio_intelligence_centre_v19_1_data_safe.py --server.port 8528
```

This companion view does not replace your existing Portfolio Intelligence dashboard. It shows the governance interpretation and points you to the truth layer.

## Interpretation guide

- `Not available` means the data does not exist or is not numeric.
- `Comparison unavailable` means the comparison should not be trusted yet.
- `TOO EARLY` means no useful sample exists.
- `WATCH` means data exists but is thin.
- `EMERGING` means evidence is starting to form.
- `USEFUL` means the sample is becoming operationally useful.
- `STRONG` means the sample is more mature.

## Why this matters

A missing baseline is not a loss. A NaN value is not negative profit. This phase forces the dashboards to stop confusing absent data with real financial performance, which is apparently a thing software needed to be told explicitly.

## Rollback

Delete these added files and folder:

```text
Engines/longitudinal_data_governance_v19_1.py
Dashboards/longitudinal_data_governance_dashboard_v19_1.py
Dashboards/portfolio_intelligence_centre_v19_1_data_safe.py
run_longitudinal_data_governance_v19_1.py
Verify_Longitudinal_Data_Governance_v19_1.py
Launch_Longitudinal_Data_Governance_v19_1.bat
Exports/LongitudinalDataGovernance_v19_1/
```

No core runtime files are modified.
