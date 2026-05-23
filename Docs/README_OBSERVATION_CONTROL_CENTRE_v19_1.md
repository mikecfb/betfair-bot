# Observation Control Centre & Longitudinal Data Quality Monitor v19.1

## Purpose

This phase is a monitoring-only layer for the Betfair research platform.

It helps you observe the live research stack over the next few weeks without constantly changing strategy logic.

It answers:

- Is the system alive?
- Are key exports fresh?
- Are live-shadow/selectivity/AUS outputs updating?
- Is the sample still too early?
- Is BALANCED still the strongest profile?
- Are AUS and UK/IRE still separated?
- Are data quality problems contaminating the research?

## Safety Position

This package is research-only and additive.

It does not:

- place live bets
- call Betfair APIs
- alter scanner logic
- alter cadence logic
- change strategy_config.json
- change database schema
- write to production trade tables
- make automatic strategy changes

All outputs are written only to:

`Exports/ObservationControlCentre_v19_1/`

## Files

- `Engines/observation_control_centre_v19_1.py`
- `Dashboards/observation_control_dashboard_v19_1.py`
- `run_observation_control_centre_v19_1.py`
- `Launch_Observation_Control_Centre_v19_1.bat`
- `Verify_Observation_Control_Centre_v19_1.py`
- `Docs/README_OBSERVATION_CONTROL_CENTRE_v19_1.md`
- `TEST_RESULTS_OBSERVATION_CONTROL_CENTRE_v19_1.txt`

## Run Order

From project root:

```powershell
python Verify_Observation_Control_Centre_v19_1.py
python run_observation_control_centre_v19_1.py --once
```

Optional watch mode:

```powershell
python run_observation_control_centre_v19_1.py --watch --interval 300
```

Dashboard:

```powershell
streamlit run Dashboards/observation_control_dashboard_v19_1.py --server.port 8525
```

## Daily Routine

1. Start scanner/live research stack as normal.
2. Run live-shadow and selectivity/AUS engines as needed.
3. Run this observer.
4. Open the dashboard.
5. Check:
   - freshness problems
   - high-severity data warnings
   - sample-size confidence
   - region integrity
   - governance stability
6. Do not change strategy because of one bad day. Yes, this is painful. Reality is rude.

## Confidence Labels

- `TOO_EARLY`: not enough closed/settled evidence
- `WATCH`: evidence forming but fragile
- `EMERGING`: meaningful but still early
- `USEFUL`: useful longitudinal sample
- `STRONG`: stronger sample over time

## Known Limitations

- Freshness uses file modification times, which can be affected by copying files.
- Winner confidence depends on upstream result feeds.
- This is an observation layer, not a strategy optimiser.
- It cannot prove profitability. It prevents you from fooling yourself quite so efficiently.
