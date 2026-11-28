# TradingView indicators (Pine Script v6)

All indicators are published on TradingView as **invite-only**. Their code is private: keep this repository private.

| Indicator | File | TradingView | What it does |
| --- | --- | --- | --- |
| GENESIS ORDER FLOW DT | `genesis_order_flow.pine` | [script](https://ru.tradingview.com/script/d8vYA675-genesis-order-flow-dt/), version 6.0 (28 Nov 2026) | Finds Sweep and Raid on a higher timeframe, waits for MSS on the chart timeframe, draws Stop, Entry, TP 1–4 and sends a JSON alert to `@tradingkzl_bot` (100 alerts: 10 markets × 10 timeframe pairs) |
| MAX block | `max_block.pine` | [script](https://ru.tradingview.com/script/hNzhhqDt-max-block/), published 28 Sep 2026 | Draws Order Blocks and Fair Value Gaps and removes them after mitigation. No alerts |
| Genesis Sweep (for students) | `../alert-bot-sweep/pine/genesis_sweep_student.pine` | [script](https://ru.tradingview.com/script/ABj0Xpp4-Genesis-Sweep/) | Version that students get access to |
| Genesis Sweep BOT | `../alert-bot-sweep/pine/genesis_sweep.pine` | private | Sends alerts to `@genesis_sweep_bot`; setup in `../alert-bot-sweep/pine/SWEEP_ALERTS.md` |

## Alert JSON (GENESIS ORDER FLOW)

```json
{"src":"GENESIS","event":"MSS","kind":"Sweep","symbol":"BTCUSD","sweep_tf":"3","mss_tf":"3","dir":"LONG",
 "level":83691.23,"stop":83690.67,"entry":84078.01,"tp1":84317.38612,"tp2":84704.72612,"tp3":85092.06612,"tp4":85479.40612,
 "mss_level":83914.53,"htf_closed":true,"mss_time":"2026-10-11 22:30","time":"2026-10-11 22:33"}
```

Targets: `TP_k = Stop + f_k × (Entry − Stop)`, `f = 1.618, 2.618, 3.618, 4.618`. Also sent: `tickerid`, `htf_closed` (false for an early sweep), `mss_time` (MSS candle time, Asia/Almaty).

## Changes (27–28 Nov 2026)

- **4.0** (v55): alerts no longer stop with `study_error`. TradingView fails when a drawing is more than ~10,000 bars back; on H1/M3 a level can be 500 hours (10,000 M3 bars) old. Drawings are now kept within 9,000 bars. Signals unchanged.
- **5.0–6.0**: the course author's Sweep rule (input «Автордың Sweep ережесі», on by default and in all alerts):
  - a later candle that wicks beyond the Stop and closes back inside the level is the same Sweep: the Stop moves to the new extreme and MSS is searched from there (first M3 MSS);
  - one close beyond the level followed by a close back inside is a false break, not a Raid: the Sweep stays until a close beyond its Stop or two closes in a row beyond the level;
  - no Raid on a level while price stays inside that Sweep's Stop.
- Alerts are moved to a new version with `pricealerts.tradingview.com/modify_restart_alert` (keeps id, name and webhook).

## Known issue

With a 60-minute Sweep and MSS on 3 or 15 minutes, MSS is sometimes taken from a farther fractal instead of the nearest left fractal of the sweep candle, and on 15 minutes the Entry is placed after the higher-timeframe candle closes instead of on the MSS candle. The auto-trading backtest of this strategy showed −17%; the fix is planned before the next backtest.

MAX block is based on "SMC VP clone v1.4"; check that script's license before selling access.
