Betfair Bot v16.5 Browser Launcher Fix
=====================================

Problem:
The existing launcher starts the Streamlit server but may not open the dashboard in the browser because it uses headless mode.

Fix:
Replace this file in C:\Users\mikec\betfair-bot:

    Launch_v16_5_Command_Centre.bat

with the patched version in this zip.

Then double-click:

    Launch_v16_5_Command_Centre.bat

The dashboard should open automatically at:

    http://localhost:8580

If the browser still does not open, manually paste that address into Chrome or Edge while the black Streamlit window remains open.
