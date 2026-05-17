# Betfair Research Terminal v17

Research-only modular dashboard. No live betting, no order placement, and no Betfair API calls.

## Install with Git

```powershell
git checkout main
git pull
git checkout -b dashboard-research-terminal-v17
```

Extract the ZIP into:

```text
C:\Users\mikec\betfair-bot
```

Verify:

```powershell
python Verify_Research_Terminal_v17.py
```

Launch:

```powershell
.\Start_Research_Terminal_v17.bat
```

Open:

```text
http://127.0.0.1:8590
```

## Modules

1. Strategic Status
2. Operations / System Health
3. Market Structure
4. Execution Quality
5. Edge Survival Funnel
6. Regime Discovery
7. Research Integrity / Walk-Forward
8. Replay & Paper Trade Audit

## Key Design Rule

The dashboard separates:

- OBSERVED data
- INFERRED analytics
- ESTIMATED execution modelling
- SIMULATED replay outputs

## Migration

Run alongside the existing dashboard first:

- Legacy: port 8580
- Research Terminal v17: port 8590

Do not replace the old dashboard until v17 is stable.

## Rollback

```powershell
git checkout main
```

or delete the added v17 files.

## Honest Status

This improves research architecture and clarity. It does not prove profitable edge.
