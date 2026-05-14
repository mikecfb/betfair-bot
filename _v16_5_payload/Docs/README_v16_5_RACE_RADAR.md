# Betfair Research Platform v16.5 Race Radar + Adaptive Region Intelligence

This is the corrected real patch package.

## Adds

- `Engines/race_radar_engine_v16_5.py`
- fixed right-side Race Radar dashboard panel
- upcoming races ordered by time-to-start
- runners/watched/candidate counts per race
- candidate funnel explanation per race
- FR region as low-priority research mode
- FR paper trading remains OFF
- live order placement remains OFF

## Apply

Run from `C:\Users\mikec\betfair-bot`:

```bat
Apply_v16_5_Race_Radar_Patch.bat
Verify_v16_5.bat
Start_Command_Centre.bat
```

## Safety

This patch does not place Betfair orders.
It does not enable live betting.
It does not enable AUS or FR paper trading.
FR is added for research visibility only.
