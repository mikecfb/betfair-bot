# UK/IRE Behaviour Confirmation Layer v16.8

Research-only upgrade for the Betfair bot project.

## What this does

This adds a second-stage confirmation layer above the existing UK/IRE candidate detection work.

The current engine can detect behaviour. This layer asks whether the detected behaviour is strong enough, liquid enough, and clean enough to deserve paper-trade attention.

It does **not**:

- place bets
- call the Betfair API
- change the database
- alter scanner configuration
- enable live betting
- enable paper trading

It only reads existing `Exports` files and writes new research outputs.

## Files added

Copy these into the project root:

```text
uk_ire_confirmation_layer_v16_8/
run_uk_ire_confirmation_layer_v16_8.py
Run_UK_IRE_Confirmation_Layer_v16_8.bat
README_UK_IRE_CONFIRMATION_LAYER_v16_8.md
Docs/PHASE_1_UK_IRE_CONFIRMATION_LAYER_v16_8.md
TEST_RESULTS_UK_IRE_CONFIRMATION_LAYER_v16_8.txt
```

## GitHub workflow

From PowerShell in:

```powershell
C:\Users\mikec\betfair-bot
```

Create a safe branch:

```powershell
git checkout -b uk-ire-confirmation-layer-v16-8
```

Extract/copy the files into the project root.

Run the tool:

```powershell
.\.venv\Scripts\activate
python run_uk_ire_confirmation_layer_v16_8.py
```

Or double-click/run:

```powershell
Run_UK_IRE_Confirmation_Layer_v16_8.bat
```

Expected outputs:

```text
Exports\uk_ire_confirmation_candidates_v16_8.csv
Exports\uk_ire_confirmation_gate_summary_v16_8.csv
Exports\uk_ire_confirmation_recommendations_v16_8.json
```

Inspect the outputs before committing. If they look sensible, stage only the source/docs:

```powershell
git add uk_ire_confirmation_layer_v16_8
git add run_uk_ire_confirmation_layer_v16_8.py
git add Run_UK_IRE_Confirmation_Layer_v16_8.bat
git add README_UK_IRE_CONFIRMATION_LAYER_v16_8.md
git add Docs/PHASE_1_UK_IRE_CONFIRMATION_LAYER_v16_8.md
git add TEST_RESULTS_UK_IRE_CONFIRMATION_LAYER_v16_8.txt
git status
git commit -m "Add UK IRE behaviour confirmation layer v16.8"
git push -u origin uk-ire-confirmation-layer-v16-8
```

Do **not** commit generated outputs unless you intentionally want research result snapshots in Git:

```text
Exports\uk_ire_confirmation_candidates_v16_8.csv
Exports\uk_ire_confirmation_gate_summary_v16_8.csv
Exports\uk_ire_confirmation_recommendations_v16_8.json
```

## How to interpret the outputs

### uk_ire_confirmation_candidates_v16_8.csv

Adds these columns to candidate validation rows:

```text
time_bucket_v16_8
odds_band_v16_8
spread_band_v16_8
liquidity_band_v16_8
confirmation_decision_v16_8
confirmation_score_v16_8
confirmation_reasons_v16_8
```

Decision meanings:

```text
CONFIRMED_PAPER_WATCH
```

Strong enough to study as a controlled paper-trade candidate pool.

```text
WAIT_FOR_CONFIRMATION
```

Interesting first-stage signal, but not confirmed enough yet.

```text
BLOCK_MARKET_STRUCTURE
```

Market structure is poor. Avoid this zone unless future research proves otherwise.

### uk_ire_confirmation_gate_summary_v16_8.csv

Summarises candidate performance by:

- confirmation decision
- time bucket
- odds band
- spread band

Use this to identify where confirmation improves or fails.

### uk_ire_confirmation_recommendations_v16_8.json

High-level recommendation file. It is valid strict JSON, with no `NaN` values.

## Important caution

This is not a final trading strategy. It is Phase 1 of the confirmation stack.

The next stage should be delayed-entry replay testing using only the `CONFIRMED_PAPER_WATCH` pool.
