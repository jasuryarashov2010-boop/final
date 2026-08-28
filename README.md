# STAR MARKET V43

Premium manual Telegram Stars/Gifts commerce bot.

## Render
Build:
`pip install -r requirements.txt`

Start:
`uvicorn app.main:app --host 0.0.0.0 --port $PORT`

Health:
`/health`

Ready:
`/ready`

## Environment
Set `BOT_TOKEN`, `DATABASE_URL`, `REDIS_URL`, `WEBHOOK_BASE_URL`, `WEBHOOK_SECRET`, `ADMIN_IDS`, and `PAYMENT_CHAT_ID` in Render Environment.

## Storage
PostgreSQL is the durable source of truth. Render Key Value / Valkey is used only for FSM, cache, rate limiting, locks, and deduplication.

## Fulfillment
No provider integration. Orders are manually fulfilled by admins. Only successfully completed orders are sent to `PAYMENT_CHAT_ID`.

## UI
HTML rich messages + native Telegram keyboards. Stars and Gifts use compact two-column catalogs with visible amount/Stars value and UZS price.
