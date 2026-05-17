# UK/IRE Delayed Entry Replay Lab v16.10

## Aim

Test whether UK/IRE candidate quality improves when the bot waits after first signal detection and enters only after the path remains structurally healthy.

## Strategy tested

- Baseline immediate entry
- 15s delayed entry
- 30s delayed entry
- 45s delayed entry
- 60s delayed entry
- 90s delayed entry

The module compares target-first, stop-first, final ticks, MFE, MAE and spread at delayed entry.

## Why this matters

Previous analysis showed the scanner often detects real movement but enters too early. A candidate may be directionally right but still suffer early adverse movement. The correct research question is therefore not just "is the signal good?" but "when does the signal become tradable?"

## Next stage

If v16.10 identifies stable delayed-entry segments, v16.11 should test walk-forward windows and commission/slippage assumptions before any paper-trade gate changes.
