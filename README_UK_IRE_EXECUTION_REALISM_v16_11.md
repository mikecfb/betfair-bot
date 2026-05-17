# Betfair v16.11 UK/IRE Execution Realism Lab

## Purpose

This package adds a **research-only realistic execution modelling lab**.

It does **not** place bets, call Betfair, modify scanner settings, or write to the database. It reads existing replay CSV exports and estimates how much of the apparent strategy edge survives realistic execution assumptions.

It models:

- queue-position risk
- unmatched orders
- partial fills
- slippage
- latency and jitter
- exit fill probability
- commission-adjusted expected ticks
- optimistic / base / conservative execution scenarios

This exists because frictionless replay can lie. Politely, confidently, and with charts.

---

## Why this matters

The previous research showed that delayed entry can improve outcomes. That is useful but incomplete.

A trade is not profitable just because a replay price moved favourably. The bot also needs to answer:

- Would the entry actually fill?
- Would it fill fully or partially?
- Would we be behind queue?
- Would the target exit fill?
- Would the stop require crossing the spread?
- Would latency change the available price?
- Would commission erase the edge?

v16.11 answers those questions conservatively using scenario modelling.

---

## Inputs expected

The tool expects these files in `Exports`:

```text
Exports/trade_replay_detail.csv
Exports/trade_replay_summary.csv
Exports/trade_lifecycle_detail.csv
Exports/uk_ire_delayed_entry_replay_v16_10.csv
Exports/uk_ire_delay_summary_v16_10.csv
Exports/uk_ire_delay_segment_summary_v16_10.csv
```

The most important input is:

```text
Exports/uk_ire_delayed_entry_replay_v16_10.csv
```

Run v16.10 first if it is missing.

---

## Installation using GitHub

From the project root:

```powershell
git checkout -b uk-ire-execution-realism-v16-11
```

Extract this ZIP into:

```text
C:\Users\mikec\betfair-bot
```

Run:

```powershell
.\.venv\Scripts\activate
python run_uk_ire_execution_realism_v16_11.py
```

---

## Outputs

The tool writes:

```text
Exports/uk_ire_execution_realism_detail_v16_11.csv
Exports/uk_ire_execution_realism_summary_v16_11.csv
Exports/uk_ire_execution_sensitivity_v16_11.csv
Exports/uk_ire_execution_realism_recommendations_v16_11.json
Exports/uk_ire_execution_realism_api_compliance_v16_11.json
```

### What each output means

| File | Meaning |
|---|---|
| `execution_realism_detail` | One row per delayed-entry replay row per execution regime |
| `execution_realism_summary` | Delay-level summary for optimistic, base, conservative assumptions |
| `execution_sensitivity` | Segment-level analysis by regime, decision, odds band and spread band |
| `recommendations` | Human-readable and machine-readable deployment guidance |
| `api_compliance` | Confirms research-only status and scans for forbidden order/API calls |

---

## How to judge effectiveness

Focus on the **base** and **conservative** regimes, not the optimistic one.

Good signs:

- `avg_net_realistic_ticks` remains positive in the base regime
- positive-net rate is above 50%
- priority segments remain positive after friction
- blocked segments are strongly negative
- conservative scenario does not collapse completely

Bad signs:

- profitable only under optimistic assumptions
- high frictionless ticks but negative realistic ticks
- low entry-fill probability
- low partial-fill ratio
- target-first logic works only with fantasy fills

The honest question is not:

> Did the price move correctly?

It is:

> Could the bot realistically enter, exit, and keep enough of the move after queue, slippage, latency, partial fills and commission?

---

## Git commit instructions

After testing, only commit the source files:

```powershell
git add uk_ire_execution_realism_v16_11
git add run_uk_ire_execution_realism_v16_11.py
git add Run_UK_IRE_Execution_Realism_v16_11.bat
git add README_UK_IRE_EXECUTION_REALISM_v16_11.md
git add Docs/UK_IRE_EXECUTION_REALISM_v16_11.md
git add TEST_RESULTS_UK_IRE_EXECUTION_REALISM_v16_11.txt
git commit -m "Add UK IRE execution realism lab v16.11"
git push -u origin uk-ire-execution-realism-v16-11
```

Do **not** commit generated `Exports` outputs unless you deliberately want snapshot reports in Git.

---

## Limitations

This is not a perfect execution model because your current CSVs do not contain full ladder reconstruction or order-stream truth.

It estimates queue and fill realism using conservative scenario assumptions. It is useful for strategy assessment, not proof of live profitability.

To improve this later, the bot should log:

- market stream publish time
- full best-price ladder depth
- submitted order timestamp
- acknowledgement timestamp
- matched-size changes
- remaining-size changes
- cancel/replace timestamps
- actual paper-order lifecycle

That future dataset will let us calibrate fill probabilities instead of estimating them. Fancy, yes. Necessary, also yes. Annoying, obviously.
