# v19.1 Scanner Sleep Governance Patch

Purpose: complete Phase 3 integration by allowing the live scanner loop to use the Phase 2 router and Phase 3 elasticity recommended sleep interval when the routing status is fresh, enabled, and not in safe mode.

## What changed

- `betfair_edge_bot.py`
  - Adds `resolve_v19_1_sleep_seconds()`.
  - Keeps v16.3 hotlist cadence as fallback baseline.
  - Uses v19.1 router/elasticity sleep when healthy.
  - Falls back to baseline when router status is missing, stale, disabled, or safe-mode.
  - Removes the old `min(baseline, router)` behaviour that prevented cadence expansion.

- `strategy_config.json`
  - Adds `market_router_v19_1.status_stale_after_seconds`.

- `Verify_Scanner_Sleep_Governance_v19_1.py`
  - Static validation for the integration patch.

## Expected behaviour

If router/elasticity recommends 45s and v16.3 recommends 15s, the scanner can now use 45s when safe.

Console should show a line such as:

```text
v19.1 cadence governance: baseline=15s, router/elasticity=45s, final=45s
Next scan in 45s
```

## Rollback

Restore the previous `betfair_edge_bot.py` and `strategy_config.json` from Git:

```powershell
git checkout -- betfair_edge_bot.py strategy_config.json
```
