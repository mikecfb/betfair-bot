# v19 API-Efficient Acquisition & Replay Integrity Architecture

## Core pipeline
Broad Market Discovery → Research Value Scoring → Acquisition Tier Assignment → Adaptive Cadence Plan → Replay Integrity Scoring → Session Health Diagnostics → Dashboard Acquisition Summary

## Acquisition tiers
| Tier | Purpose | Suggested cadence |
|---|---|---|
| LOW_VALUE_DISCOVERY | Sparse scanning only | ~120s |
| WATCHLIST | Monitor for improvement | ~45s |
| ACTIVE_TRACKING | Regular tracking | ~15s |
| HOT_REPLAY_CAPTURE | Replay-grade tracking | ~5s |

## Session recovery design
For INVALID_SESSION_INFORMATION: stop polling, back off, attempt controlled re-login once, resume only after success, and surface status on dashboard.

## Streaming vs polling
Recommended future architecture: polling for broad discovery, higher-cadence polling or streaming for hot replay-capture markets.
