# v16.1.1 Command Centre Control Repair

Fixes the two problems seen after v16.1:

1. Duplicate CMD windows caused by the browser-launch helper command.
2. Health Check freezing the dashboard because one-shot jobs were run synchronously inside Streamlit.

## Changes

- Replaces the launcher with a single-CMD version.
- Starts one-shot engines in the background.
- Writes engine output to `Logs/engine_<engine>_v16_1_1.log`.
- Adds engine log viewing inside the Compliance & Health tab.
- Keeps the dashboard responsive after pressing Health Check, Market Summary, Replay, Regional, Adaptive Paper, or Compliance buttons.
- Replaces deprecated `use_container_width` calls with the newer `width="stretch"` parameter to reduce console spam.

## Install

Extract into:

`C:\Users\mikec\betfair-bot`

Run:

`Verify_v16_1_1.bat`

Then launch:

`Start_Command_Centre.bat`

Open:

`http://localhost:8620`

## Safety

Research-only. No live betting. No Betfair order placement. AUS paper trading remains disabled.
