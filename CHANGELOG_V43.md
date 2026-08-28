# STAR MARKET V43 — Changelog

- Clean rebuild based on V42 with runtime hardening.
- Fixed admin dashboard callback.
- Fixed admin ticket HTML escaping.
- Added multi-format broadcast source-message support with resumable 15-user batches.
- Added broadcast source chat/message fields.
- Contest duration accepts quick buttons and `1 soat`, `2 soat 30 daqiqa`, `90 daqiqa`, `1 kun` forms.
- Contest user leaderboard uses a single join query instead of N+1 user queries.
- Added subscription guards to contest callbacks and ticket FSM steps.
- Added localized contest timestamps.
- Added safe Telegram HTML escaping for dynamic contest/user text.
- Hardened order promo revalidation at confirmation time.
- Current Render Blueprint puts Key Value under `services`, references Postgres via `fromDatabase`, and Key Value via `fromService`.
- Fresh database schema uses proper PostgreSQL boolean columns.
- Provider fulfillment remains disabled; fulfillment is manual.
- Animation file IDs and legacy log/public feed IDs remain unused.
