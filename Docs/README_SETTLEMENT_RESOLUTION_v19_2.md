# Settlement Resolution Diagnostic & Asynchronous Result Reconciliation v19.2

Research-only diagnostic phase for finding why race outcome data is not entering reports.

## What it does

This phase traces the chain from candidate source to live shadow trade, settlement tracker and prospective governed ledger. It audits identifier persistence, builds a pending-settlement queue, classifies failure reasons, and refuses to invent winners when result truth is missing.

## Safety

This phase:

- does not place bets
- does not call order placement methods
- does not modify scanner logic
- does not modify cadence logic
- does not mutate `strategy_config.json`
- does not modify DB schema
- writes only to `Exports/SettlementResolution_v19_2/`

## Run order

```powershell
python Verify_Settlement_Resolution_v19_2.py
python run_settlement_resolution_v19_2.py --once
streamlit run Dashboards/settlement_resolution_dashboard_v19_2.py --server.port 8531
```

## Outputs

Created under `Exports/SettlementResolution_v19_2/`:

- `pending_settlement_queue_v19_2.csv`
- `settlement_identity_audit_v19_2.csv`
- `settlement_chain_field_audit_v19_2.csv`
- `settlement_resolution_attempts_v19_2.csv`
- `settlement_failure_reasons_v19_2.csv`
- `settlement_resolution_summary_v19_2.json`
- `settlement_plain_english_report_v19_2.md`

## Interpretation

Important failure labels:

- `RESULT_FEED_NOT_AVAILABLE`: identifiers may exist, but no supported official/manual result feed is available.
- `MISSING_MARKET_ID`: deterministic settlement impossible until market identifiers are persisted.
- `MISSING_SELECTION_ID`: deterministic backed-runner outcome matching impossible until selection identifiers are persisted.
- `RESULT_LOOKUP_TOO_EARLY`: race has not passed the safe post-off delay.
- `TRADE_ID_NOT_PERSISTED`: the settlement chain cannot reliably track the research trade.

## Future result feed support

The resolver is designed to accept future result files from:

- `Exports/SettlementResolution_v19_2/official_results_input_v19_2.csv`
- `Exports/SettlementResolution_v19_2/manual_results_input_v19_2.csv`
- `Exports/BetfairMarketResults_v19_2/market_results_v19_2.csv`

This package does not scrape websites and does not call external result feeds.

## Rollback

Delete these additive files:

- `Engines/settlement_resolution_v19_2.py`
- `run_settlement_resolution_v19_2.py`
- `Dashboards/settlement_resolution_dashboard_v19_2.py`
- `Verify_Settlement_Resolution_v19_2.py`
- launch BAT files
- `Docs/README_SETTLEMENT_RESOLUTION_v19_2.md`
- `Exports/SettlementResolution_v19_2/`

No core system files are modified.
