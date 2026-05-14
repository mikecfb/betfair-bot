# Betfair API Compliance Findings - v14.7

## Summary
v14.7 is a compliance and reliability patch. It does not attempt to improve the trading model directly. Its job is to make the existing research scanner safer and cleaner under Betfair API operating expectations.

## Main issue found
The scanner was requesting `order_projection="EXECUTABLE"` and `match_projection="ROLLED_UP_BY_AVG_PRICE"` inside `list_market_book`.

For a research/paper-only scanner, these projections are unnecessary. The bot is not placing real bets, so it does not need account order state or matched order state.

## Why this matters
Betfair's own developer support guidance says `listMarketBook` rate-limiting becomes relevant when requesting OrderProjection or MatchProjection. Removing those projections lowers avoidable rate-limit risk while preserving price ladder data.

## Compatibility impact
Expected effect on behavioural intelligence: **neutral**.

The scanner uses:
- best available back price
- best available lay price
- available back/lay size
- spread ticks
- traded volume / total matched
- price history snapshots
- momentum
- behavioural confidence outputs

Those are obtained through price projection and saved snapshots, not account order/match projections.

## Practical effect
v14.7 should make the scanner:
- less likely to trigger avoidable `TOO_MANY_REQUESTS` errors
- easier to audit
- safer against accidental duplicate scanner launches
- clearer about whether unsafe projection calls are occurring

## Risk
If any future module genuinely needs live account order state, it should not silently re-enable projections inside the scanner. It should be isolated into a separate order-management module with explicit safety checks.

## Recommendation
Keep v14.7 compliance mode enabled during research and paper-trading phases.
