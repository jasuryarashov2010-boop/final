# STAR MARKET V43 — Final Deep Audit

## Product contract
- Manual Stars/Gifts commerce only; no external fulfillment provider.
- Orders are fulfilled manually by admins.
- Successful order notification is sent only to `PAYMENT_CHAT_ID`.
- Legacy `LOG_CHAT_ID` and `PUBLIC_FEED_CHAT_ID` are not used.
- Animation file IDs are not used.

## User experience
- Premium HTML messages with compact native Telegram buttons.
- Stars catalog is a 2-column package grid showing quantity and price.
- Custom Stars input accepts grouped integer formats without accepting decimals.
- Gift catalog is a 2-column grid with Stars value + calculated UZS price.
- Gift search/popular/new filters retain pagination context.
- Checkout stores a durable 5-minute price quote and rate snapshot.
- Contest creation uses duration buttons and natural language duration input such as `1 soat`, `2 soat 30 daqiqa`, `90 daqiqa`, and `1 kun`.
- Contest display includes an individualized referral link and localized Asia/Tashkent time.

## Admin UX
- Exactly four admin sections, exactly 15 actions per section.
- Commerce: catalog, pricing, promo, cashback, loyalty, limits.
- Users: CRM, wallet adjustments, moderation, order operations, broadcast.
- Marketing: contests, channels, referral, leaderboard, announcements.
- System: finance, analytics, risk, support, maintenance, services, payment settings, audit, cache, diagnostics, security.
- Destructive delete actions hard-delete the selected contest/product/promo/channel record where the corresponding feature is intended to be permanent.

## Reliability
- PostgreSQL is the durable source of truth.
- Redis/Valkey is limited to FSM/cache/coordination data.
- Money uses Decimal/Numeric.
- Wallet changes are row-locked and idempotent.
- Order transitions are validated by a central state machine.
- Promo usage is revalidated under a row lock when an order is finally confirmed.
- Contest user reads do not run winner finalization or `FOR UPDATE` in the normal user path.
- Contest leaderboard uses one SQL join instead of N+1 user queries.
- Callback handlers avoid duplicate acknowledgement paths.
- A global aiogram error handler prevents unhandled UI exceptions from becoming silent user dead-ends.

## Database
- Fresh database schema is expected.
- Critical boolean fields (`contests.active`, `users.blocked`, `product_settings.enabled`) are checked at startup.
- This build intentionally does not perform unsafe in-place migration of an old incompatible schema.

## Broadcast
- Admin can send text/photo/video/other Telegram message types by storing source chat/message IDs and using copy-message delivery in batches of 15.
- The admin gets a continuation button for the next batch, keeping each webhook request bounded.

## Render
- Web service uses `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
- Postgres is declared in `databases`.
- Key Value is declared in `services` as `type: keyvalue`.
- `DATABASE_URL` is wired from the Postgres connection string and `REDIS_URL` from the Key Value connection string.
- Current Render documentation states new Key Value instances run Valkey and are configured in the `services` list. 

## Verification performed in this workspace
- AST parse: PASS
- Python compileall: PASS
- Pure parser/username/duration tests: PASS
- Admin 4x15 menu contract: PASS
- Required admin callback coverage: PASS
- Forbidden legacy token scan: PASS
- Render YAML structural checks: PASS
- ZIP integrity check: PASS

## External integration boundary
Real Telegram API behavior, real Render Postgres connectivity, and real Render Key Value connectivity must still be exercised by deploying with valid credentials. No offline test can honestly certify every external-service behavior.
