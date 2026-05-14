Betfair Research Platform v14.9
Platform Control + Paper Trading Visibility Repair

Purpose
-------
v14.9 fixes two operational problems:

1. Too many separate dashboards and launchers.
2. The old Paper Trading Sessions dashboard makes it look as if nothing useful is happening because it only shows database paper_trades for the active session.

What v14.9 adds
---------------
- New platform control dashboard on port 8590.
- Start buttons for scanner, executive dashboard and paper dashboard.
- Paper visibility bridge combining:
  - database paper_trades
  - v14.6 adaptive live paper simulations
  - v14.8 adaptive execution simulations
  - v14.5 backtest simulations if present
- Repaired Paper Trading Visibility dashboard on port 8507.
- Clear distinction between:
  - actual scanner-driven paper trades
  - replay-simulated adaptive paper trades

Important
---------
This patch does NOT place real bets.
This patch does NOT enable live Betfair execution.
AUS paper trading remains disabled.
The scanner still needs to be running to collect new live market data.

Install
-------
Extract this zip into:
C:\Users\mikec\betfair-bot

Run:
Verify_v14_9.bat

Then launch:
Launch_v14_9_Platform_Control.bat

Open:
http://localhost:8590

For the repaired paper dashboard:
Launch_v14_9_Paper_Trading_Visibility.bat
http://localhost:8507

How to read the new paper dashboard
-----------------------------------
If 'Actual scanner paper trades' is zero but 'Adaptive simulated trades' is positive, that means the intelligence layer is producing tradeable research evidence, but the live scanner paper-trading path is not yet fully using the adaptive intelligence.

That is not a failure of the intelligence layer. It is evidence that the next progression should be adaptive-intelligence-to-live-paper-trade wiring.
