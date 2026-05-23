
# Shadow Discovery Paper Trader v19.1 - Full Analytics Patch

## Purpose

Creates an isolated research-only shadow portfolio based on discovery/fill-quality candidates.

It answers:

> Does a separate discovery-led shadow paper trader show a clearer visual path toward profitability without contaminating the existing paper trader baseline?

## Run

```powershell
python Verify_Shadow_Discovery_Paper_Trader_v19_1.py
python run_shadow_discovery_paper_trader_v19_1.py
```

## Output folder

```text
Exports\ShadowDiscoveryPaperTrader_v19_1\
```

## Inspect first

```text
shadow_discovery_go_no_go_v19_1.json
shadow_portfolio_summary_v19_1.csv
shadow_bankroll_curve_v19_1.csv
shadow_profitability_by_family_v19_1.csv
shadow_vs_existing_paper_trader_v19_1.csv
dashboard_shadow_equity_curve_v19_1.csv
```

## Safety

This layer does not:
- call Betfair API
- place orders
- modify existing paper trader
- modify database schema
- write production trade tables
- modify scanner/router/cadence/execution gates
