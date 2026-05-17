# Phase 1: UK/IRE Behaviour Confirmation Layer v16.8

## Purpose

The existing UK/IRE engine can detect candidate behaviour. The problem identified from the current files is that first-stage detection is not selective enough. The system often sees movement, but the market does not always offer a clean trade.

This phase introduces a confirmation layer that blocks poor market structure and separates:

- confirmed paper-watch candidates
- candidates that need further confirmation
- structurally poor markets to suppress

## Research findings behind the build

The uploaded UK/IRE files showed:

- realised paper trading is not catastrophically broken, but still unprofitable overall
- market behaviour is not random
- outcomes are very sensitive to timing, spread and odds band
- simple momentum alone is not enough
- wide-spread/low-quality markets need hard suppression
- the system's strongest immediate edge is likely market elimination rather than prediction

## Confirmation features

The layer uses only information available at the candidate timestamp:

- quality grade
- spread ticks
- total matched
- visible back/lay size
- momentum ticks
- acceleration ticks
- minutes to start
- odds band
- projected one-tick profit

It does not use future outcome fields to classify the candidate. Future outcome fields are used only for offline validation summaries.

## Hard suppressions

The layer blocks candidates when:

- odds are outside the practical confirmation range
- spread is 7+ ticks
- spread is wide without enough matched liquidity
- touch depth is too weak
- market is too close to the off

## Research-only output

This tool writes:

```text
Exports/uk_ire_confirmation_candidates_v16_8.csv
Exports/uk_ire_confirmation_gate_summary_v16_8.csv
Exports/uk_ire_confirmation_recommendations_v16_8.json
```

No scanner code is modified.
No paper trading setting is changed.
No live betting is introduced.

## Next recommended phase

Phase 2 should build a delayed-entry replay engine that tests whether `CONFIRMED_PAPER_WATCH` candidates perform better if entry is delayed until:

- persistence continues
- spread remains tight
- liquidity does not collapse
- adverse movement remains controlled

Only after that should this layer be considered for paper-trade gating.
