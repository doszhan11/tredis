# GENESIS ORDER FLOW alert bot (@tradingkzl_bot)

Telegram bot that receives GENESIS ORDER FLOW alerts from TradingView and sends them to subscribers of each market, with a picture and the levels in Kazakh.

- Code: `main.py` (Python, python-telegram-bot, aiohttp, Pillow) and `botmon.py` (monitoring, the same file in both alert bots).
- Flow: TradingView alert (JSON) → `POST /webhook/<WEBHOOK_SECRET>` → text from a Kazakh template + schematic picture → users who chose this market.
- Data: `users.json`, `prefs.json`, `settings.json` in `DATA_DIR` (Railway volume `/data`). These files are user data and are never committed.
- Railway: project `zoological-reverence`, service `web`. The live service still deploys from the older repo `doszhan11/trd_bot`; this folder is the copy kept in the TREDIS monorepo.
- Variables: see `.env.example`.

The indicator code is in `../indicators/genesis_order_flow.pine`.

## Monitoring (`botmon.py`)

- Every Telegram send goes through a delivery ledger: no duplicates after restarts, retries for network errors, a resend marked «🔁» when Telegram did not answer.
- Warns admins when TradingView goes silent: all alerts, one market, or one alert stream (each of the 100 market × timeframe alerts).
- Checks the other bot's `/health`, sends a daily report at 09:00 Almaty. Admin screens: «🩺 Мониторинг», «📊 Нарықтар».
- Alert JSON may contain `mss_time` (the real MSS candle time); the message then shows «🕒 MSS свечасы».

Tests: `python -I tests/harness.py` (fake Telegram, no real token).
