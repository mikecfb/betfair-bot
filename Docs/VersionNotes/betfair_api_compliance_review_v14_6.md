# Betfair API Compliance Review - Betfair Research Platform v14.6

Date: 13 May 2026

## Scope reviewed

This review looked at:

- the uploaded project snapshot `betfair_bot_project_snapshot_clean.zip`
- the active scanner file `betfair_edge_bot.py`
- the v14.6 adaptive live paper trading patch
- current Betfair public developer guidance available on 13 May 2026

This is a technical compliance review, not legal advice.

## Executive conclusion

The current platform is broadly low risk because it is research-first and paper-only. I found no live Betfair order placement code in the uploaded scanner or v14.6 patch. The system currently uses market catalogue and market book reads, then creates local paper/research records.

However, there are several improvements strongly recommended before any move toward live execution:

1. Remove unnecessary `order_projection` and `match_projection` from `list_market_book` calls while no real orders exist.
2. Add a formal API rate-limit guard around all Betfair calls.
3. Add a compliance mode switch: `delayed_or_historical_research` versus `live_betting_mode`.
4. Keep live order execution disabled unless a separate safety gate, audit log, timeout handler, and transaction counter exist.
5. Rename v14.6 wording from “live paper trading” to “active paper trading” to avoid implying real-money execution.

## Current bot behaviour found

### Scanner API usage

`betfair_edge_bot.py` currently:

- logs in using `betfairlightweight.APIClient`
- calls `list_market_catalogue`
- calls `list_market_book` in chunks
- scans GB, IE, and AU win markets
- stores snapshots, candidates, paper trades, scan runs and research CSVs locally

Current config:

- scan interval: 60 seconds
- max markets: 40
- market book chunk size: 8
- paper mode: true
- countries: GB, IE, AU
- paper trading enabled regions: UK_IE only

### Live betting check

I found no usage of:

- `place_orders`
- `placeOrders`
- `cancel_orders`
- `replace_orders`
- real exchange execution functions

The v14.6 patch is also local CSV/research processing only and does not call the Betfair API.

## Betfair rule/guidance comparison

### 1. Request size / market data limits

Betfair states that for `listMarketBook`, `listMarketCatalogue`, and `listMarketProfitandLoss`, the data requested must stay within a weighted limit: `sum(weight) * number of market ids` must not exceed 200 points per request. If exceeded, Betfair returns `TOO_MUCH_DATA`.

Current assessment:

- With `market_book_chunk_size = 8`, the scanner appears conservative.
- The code requests `EX_BEST_OFFERS` and `EX_TRADED` at depth 3.
- I would still add a local request-weight guard, because this is safer than assuming future changes remain under the limit.

Risk level: Low now, medium if more projections/deeper ladders are added.

### 2. Per-market request frequency

Betfair vendor product requirements say that if using `listMarketBook/listRunnerBook`, an application should not make more than five market price/runner requests per market in any one second.

Current assessment:

- The scanner currently scans approximately once every 60 seconds.
- That is comfortably below five requests per market per second.
- Risk increases only if we later add faster scanning, multiple launchers, or duplicate bot instances.

Risk level: Low, provided duplicate scanner processes are prevented.

### 3. Concurrent request and TOO_MANY_REQUESTS risk

Betfair notes that `TOO_MANY_REQUESTS` can occur because of concurrent request limits and that rate limiting applies to the logged-in account ID, not just one session.

Current assessment:

- The scanner is sequential and low frequency.
- The known project issue of duplicate dashboards/launchers is not itself dangerous unless it starts duplicate scanners.
- The scanner should have a lock file or single-instance guard to prevent two scanner loops using the same account at once.

Risk level: Medium until a single-instance scanner guard exists.

### 4. Unnecessary order/match projections

Betfair says listMarketBook rate limiting can apply when asking for `OrderProjection` or `MatchProjection`.

Current scanner currently includes:

```python
order_projection="EXECUTABLE"
match_projection="ROLLED_UP_BY_AVG_PRICE"
```

Current assessment:

- Because the platform is paper-only and does not maintain live orders, these projections are unnecessary.
- Removing them should reduce load and avoid stricter rate-limit behaviour.

Risk level: Medium but easy to fix.

### 5. Research/simulation data use

Betfair vendor product requirements state that where data is required for testing, analysis, training, or simulation modes, delayed data App Key or historical data services must be used.

Current assessment:

- Your project is explicitly a research/simulation platform.
- If using a live data app key purely for research/paper trading, that may be a compliance concern depending on your Betfair account/app classification.
- The safest structure is:
  - use historical data for backtesting
  - use delayed app key for simulation/research where possible
  - use live app key only if/when the software is genuinely supporting betting activity on your own account and complies with Betfair rules

Risk level: Medium/high until app-key status and intended use are confirmed.

### 6. Login/session management

Betfair non-interactive bot login requires a self-signed certificate linked to the Betfair account. The docs also warn of temporary bans for too many successful login requests per minute.

Current assessment:

- The scanner logs in once at startup, which is fine.
- It does not appear to repeatedly login in the main scan loop.
- Add keep-alive/session renewal handling rather than restarting/login-looping on session expiry.

Risk level: Low now, but add keepAlive handling for resilience.

### 7. Future live betting safety

Betfair states that if a `placeOrders`/`replaceOrders` call times out, you should check `listCurrentOrders` before placing further orders. Betfair also documents request-size limits such as 250 betIds/marketIds in some request contexts.

Current assessment:

- No live order code currently exists.
- If live execution is ever added, it must include:
  - explicit manual enable flag
  - paper-to-live separation
  - request UUIDs/idempotency
  - timeout reconciliation using current orders
  - max exposure caps
  - max transactions/hour counter
  - stop button
  - audit log
  - minimum stake validation
  - in-play delay awareness

Risk level: Low now because live orders are absent. High if live execution is added casually.

### 8. Transaction charges

Betfair developer support says transaction charges may apply if exceeding 5000 placed/failed transactions per hour. Another support article clarifies that transactions include unmatched, matched, cancelled and lapsed bets, while successful cancellations do not count as extra transactions.

Current assessment:

- No live orders means no transaction-charge risk now.
- Any future execution engine needs a transaction counter and throttler.

Risk level: None now, future risk if live betting enabled.

## Recommended next patch: v14.7 API Compliance & Safety Guard

I recommend a small, defensive compliance patch before any further trading expansion.

### Additions

1. `api_compliance_guard.py`
   - central request throttle
   - per-operation logging
   - request spacing
   - TOO_MANY_REQUESTS backoff
   - TOO_MUCH_DATA handling
   - single scanner instance lock

2. Scanner patch
   - remove `order_projection` and `match_projection` from market data calls unless explicitly needed
   - add compliance guard wrapper around `list_market_catalogue` and `list_market_book`
   - add user-readable scan compliance summary

3. New dashboard/report
   - API calls per scan
   - market-book calls per minute
   - scanner instance status
   - last API error
   - current mode: delayed/historical/live

4. Config additions

```json
{
  "api_compliance_mode": "research_paper_only",
  "live_order_execution_enabled": false,
  "allow_order_projection": false,
  "allow_match_projection": false,
  "max_market_book_calls_per_minute": 30,
  "min_seconds_between_market_book_batches": 0.25,
  "single_scanner_instance_required": true
}
```

## Go / no-go position

### Safe to continue now

- local research analysis
- paper trading
- replay/backtest analysis
- historical data testing
- delayed-data simulation
- UK/IE paper-only adaptive strategy testing
- AUS collection only, no paper trading

### Do not do yet

- live exchange order placement
- automatic real-money staking
- rapid polling below current safe intervals
- multiple scanner instances
- live API research mode without confirming app-key/data-use status

## Final verdict

The platform is not currently behaving like a dangerous exchange bot. It is behaving like a market-data research tool with simulated paper trading. That is good.

The main technical issue is not live-order risk. The main issue is that the scanner should be more formally API-compliance-aware before we keep adding intelligence layers.

The next sensible move is v14.7: API Compliance & Safety Guard.

That should happen before any future step toward real-money execution.
