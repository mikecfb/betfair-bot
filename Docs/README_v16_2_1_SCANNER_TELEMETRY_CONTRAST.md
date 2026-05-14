# v16.2.1 Scanner Telemetry + Command Centre Readability Repair

## Purpose
This is a focused repair for the v16 command centre.

It improves:
- visibility of scanner telemetry on the dashboard
- tab contrast and selected-tab clarity
- card contrast and section hierarchy
- sidebar scanner status detail
- market/race scan counts shown clearly
- paper-trade visibility panels
- scanner log preview

## New visible scanner telemetry
The Executive Summary now shows:
- scanner running/stopped status
- last scan age
- markets found
- runners seen
- candidates found
- paper trades opened
- regions found
- scanner PID and lock state

## Install
Extract into the project root:

`C:\Users\mikec\betfair-bot`

Run:

`Apply_v16_2_1_Scanner_Telemetry_Contrast_Repair.bat`

Then:

`Verify_v16_2_1.bat`

Launch:

`Start_Command_Centre.bat`

Open:

`http://localhost:8620`

## Safety
Still research-only.
No live betting.
No Betfair order placement.
AUS paper trading remains disabled unless explicitly enabled later.
