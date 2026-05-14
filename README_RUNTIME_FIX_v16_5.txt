v16.5 runtime fix

This fixes two issues:
1. Dashboard opened from old launcher chain / multiple browser tabs.
2. Race Radar showing MODULE_MISSING because behavioural_watchlist_v16_5.py was not found/imported.

Install:
1. Extract this zip anywhere, for example Downloads.
2. Double-click Apply_v16_5_Runtime_Fix.bat.
3. Close all existing Streamlit/CMD dashboard windows.
4. Open C:\Users\mikec\betfair-bot\Launch_v16_5_Command_Centre.bat.
5. Browse to http://localhost:8580.

Then run Run_v16_5_Behavioural_Watchlist.bat once after the scanner has collected data.
