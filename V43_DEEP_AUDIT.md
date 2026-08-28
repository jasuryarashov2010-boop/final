# STAR MARKET V43 — Deep Audit

## Runtime
- Python AST / compileall checks required before packaging.
- All four admin sections contain exactly 15 menu actions.
- Admin dashboard callback points to the existing `a:dash` route.
- Ticket output HTML-escapes operator/user text.
- Contest read path does not finalize or row-lock for ordinary users.
- Contest leaderboard uses a single SQL join.
- Contest callbacks and support FSM paths enforce the subscription guard.
- Order promo is revalidated under a row lock at confirmation time.

## Data
- PostgreSQL is the durable source of truth.
- Redis/Valkey is used for FSM, cache, rate limiting, locks, and dedupe.
- Money uses Decimal/Numeric.
- Fresh schema is required; this build does not attempt unsafe in-place conversion of old schemas.

## UI
- HTML is used for structured messages; native Telegram buttons are used for actions.
- Stars/Gifts remain compact 2-column catalogs with amount and current price.
- Contest shows an individual referral link to each participant/viewer.
- No animation file IDs are used.

## Fulfillment
- No external provider integration.
- Orders are manually fulfilled by admins.
- Only completed successful orders are sent to `PAYMENT_CHAT_ID`.
- `LOG_CHAT_ID` and `PUBLIC_FEED_CHAT_ID` are intentionally not used.

## Deployment
- Render web service + PostgreSQL + Key Value.
- Current Blueprint schema places Key Value in `services` and Postgres in `databases`.
