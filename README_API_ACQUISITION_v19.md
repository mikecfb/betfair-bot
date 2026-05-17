# Betfair v19 API-Efficient Acquisition & Replay Integrity Framework

Research-only framework for improving data acquisition efficiency, replay continuity, telemetry quality, and session recovery planning.

## It does NOT
- call Betfair API
- place bets
- alter scanner behaviour
- alter paper trading
- mutate the database
- use multiple accounts
- bypass compliance limits

## Install
```powershell
git checkout main
git pull
git checkout -b api-acquisition-v19
```
Extract into:
```text
C:\Users\mikec\betfair-bot
```

## Run
```powershell
python run_api_acquisition_v19.py
```

## Verify
```powershell
python Verify_API_Acquisition_v19.py
```

## Outputs
Created under:
```text
Exports\Acquisition_v19\
```

## Dashboard integration
```python
from dashboard_acquisition_panel_v19 import render_acquisition_panel
render_acquisition_panel()
```

## Rollback
Delete:
```text
api_acquisition_v19/
run_api_acquisition_v19.py
Verify_API_Acquisition_v19.py
dashboard_acquisition_panel_v19.py
README_API_ACQUISITION_v19.md
Docs/API_ACQUISITION_v19_ARCHITECTURE.md
```
Generated outputs can be deleted from `Exports\Acquisition_v19\`.
