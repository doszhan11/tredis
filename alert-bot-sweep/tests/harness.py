"""GENESIS SWEEP ботының тесті. Нақты токенсіз, жалған Telegram ботпен жұмыс істейді.
Іске қосу:  /Users/doszhan/trd_bot/venv/bin/python -I tests/harness.py
"""
import asyncio, json, os, shutil, sys, tempfile
from datetime import datetime, timezone
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = tempfile.mkdtemp(prefix="sweeptest_")
os.environ.update(DATA_DIR=DATA, BOT_TOKEN="123:FAKE", OWNER_IDS="1, 2", ADMIN_IDS="5", WEBHOOK_SECRET="s3cret",
                  PEER_HEALTH_URL="")
sys.path.insert(0, ROOT)
import main as M
import botmon
from telegram.error import Forbidden, NetworkError, TimedOut

sent, edits = [], []
FAIL = {}   # uid -> list of exceptions to raise on next sends


class FakeBot:
    async def _maybe_fail(self, chat_id):
        q = FAIL.get(chat_id)
        if q:
            raise q.pop(0)

    async def send_message(self, chat_id, text, **kw):
        await self._maybe_fail(chat_id)
        sent.append(("msg", chat_id, text, kw.get("reply_markup")))

    async def send_photo(self, chat_id, photo, caption=None, **kw):
        await self._maybe_fail(chat_id)
        sent.append(("photo", chat_id, caption, len(photo)))

    async def get_me(self):
        return SimpleNamespace(username="test_bot")


bot = FakeBot()
M.tg_app = SimpleNamespace(bot=bot, updater=SimpleNamespace(running=True))
fails = []


def ok(c, m):
    print(("PASS " if c else "FAIL ") + m)
    if not c:
        fails.append(m)


def user(uid, name="User", username="u"):
    return SimpleNamespace(id=uid, full_name=f"{name} {uid}", first_name=name, username=f"{username}{uid}")


async def msg(uid, text, cmd=None, ud=None):
    ud = {} if ud is None else ud
    out = []

    async def reply_text(t, reply_markup=None, **k):
        out.append(t)
        sent.append(("msg", uid, t, reply_markup))
    m = SimpleNamespace(text=text, reply_text=reply_text)
    upd = SimpleNamespace(effective_user=user(uid), message=m, effective_chat=SimpleNamespace(id=uid))
    await (cmd or M.on_text)(upd, SimpleNamespace(bot=bot, user_data=ud))
    return out, ud


async def cb(uid, data, ud=None):
    ud = {} if ud is None else ud

    async def answer(*a, **k): pass

    async def emt(text, reply_markup=None, **k): edits.append((uid, data, text, reply_markup))
    q = SimpleNamespace(data=data, from_user=user(uid), answer=answer, edit_message_text=emt,
                        message=SimpleNamespace(text="old"))
    await M.on_cb(SimpleNamespace(callback_query=q, effective_user=user(uid)), SimpleNamespace(bot=bot, user_data=ud))
    return edits[-1] if edits else None


def ev(**kw):
    e = {"tf": "60", "dir": "SHORT", "entry": "4176.40", "sweep": "4182.10", "sl": "4185.30", "tp1": "4171.95",
         "tp2": "4165.20", "c1h": "4178.70", "c1l": "4165.20", "c2h": "4185.30", "c2l": "4174.80"}
    e.update(kw)
    return e


def payload(sym="XAUUSD", tid=None, events=None, t="1793900000"):
    return {"src": "SWEEP", "symbol": sym, "tickerid": tid or f"FOREXCOM:{sym}", "time": t, "events": events or [ev()]}


def ts(y, mo, d, h, mi=0):
    return datetime(y, mo, d, h, mi, tzinfo=timezone.utc).timestamp()


async def run():
    # --- іске қосылу (post_init сияқты)
    M.users.update(M.rj("users.json", {}))
    M.settings.update(M.rj("settings.json", {}))
    if "owners" not in M.settings and M.OWNER_IDS:
        M.set_owners(M.OWNER_IDS)
    M.seed_admins()
    M.ensure_owner_records()
    ok(M.owner_ids() == {1, 2} and M.is_admin(5), "owners and admin seeded")

    # --- жаңа оқушы
    r, ud = await msg(10, "/start", M.cmd_start)
    ok(ud.get("await_name"), "new user asked for name")
    await msg(10, "Aliya Test", ud=ud)
    ok(M.U(10)["status"] == "pending", "application pending")
    await cb(1, "ap:10")
    await msg(10, "@aliya_tv")
    await cb(2, "ok:10")
    ok(M.U(10)["status"] == "active", "student activated")
    for uid, name in ((11, "Beka"), (12, "Dana")):
        _, ud = await msg(uid, "/start", M.cmd_start)
        await msg(uid, f"{name} Test", ud=ud)
        await cb(1, f"ap:{uid}")
        await msg(uid, f"@{name.lower()}_tv")
        await cb(1, f"ok:{uid}")
    ok(all(M.U(u)["status"] == "active" for u in (10, 11, 12)), "three students active")

    # --- баптау: 10 → XAUUSD H1, 11 → XAUUSD H1 + OANDA, 12 → XAUUSD M12
    for d in ["m:mk", "mt:-", "mt:XAUUSD", "m:tf", "tt:240"]:
        await cb(10, d)
    ok(M.P(10)["markets"] == ["XAUUSD"] and M.P(10)["tfs"] == ["60"], f"user buttons work: {M.P(10)}")
    for d in ["mt:XAUUSD_OANDA", "tt:240"]:
        await cb(11, d)
    for d in ["tt:60", "tt:240", "tt:12"]:
        await cb(12, d)
    ok(M.P(12)["tfs"] == ["12"], f"M12 selectable: {M.P(12)}")

    # --- маршрут
    sent.clear(); await M.process(payload())
    ok(sorted(s[1] for s in sent if s[0] == "photo") == [10, 11], f"H1 XAUUSD → 10, 11: {[(s[0], s[1]) for s in sent]}")
    sent.clear(); await M.process(payload(t="1793900900"))
    ok(sent == [], "same signal with another alert time is a duplicate")
    sent.clear(); await M.process(payload(tid="OANDA:XAUUSD", events=[ev(entry="4170.00")]))
    ok([s[1] for s in sent if s[0] == "photo"] == [11] and "XAUUSD (OANDA)" in sent[0][2], "OANDA market routed separately")
    sent.clear(); await M.process(payload(events=[ev(tf="12", entry="4171.00")]))
    ok([s[1] for s in sent if s[0] == "photo"] == [12], "M12 routed to M12 subscriber")

    MON = M.MON
    # --- бот қайта іске қосылса да қайталанбайды
    MON.save(force=True)
    mon2 = botmon.BotMonitor("T", DATA, M.TZ)
    k = [k for k in MON.s["sig"]][0]
    ok(not mon2.first_seen(k), "duplicate remembered after restart (monitor.json)")

    # --- бір адамға екі рет кетпейді (тіпті сигнал кілті қайта өңделсе де)
    sent.clear()
    await MON.dispatch(k, "X", {}, [10], lambda uid: M.deliver(uid, M.SWEEP_TEST, None))
    ok(sent == [] and MON.s["days"][MON._day()].get("dup_users", 0) >= 1, "same signal never sent twice to one user")

    # --- ботты бұғаттаған адам
    FAIL[11] = [Forbidden("Forbidden: bot was blocked by the user")]
    sent.clear(); await M.process(payload(events=[ev(entry="4160.00")]))
    ok([s[1] for s in sent if s[0] == "photo"] == [10] and "11" in MON.s["perm"], "blocked user recorded, others delivered")
    ok("Beka" in MON.status_text() and "бұғаттаған" in MON.status_text(), "status shows who blocked the bot")

    # --- желі үзілсе: қатарда қайталау, сосын кезек арқылы қайта жіберу
    conn = lambda: NetworkError("httpx.ConnectError: ")
    FAIL[10] = [conn() for _ in range(4)]
    sent.clear(); await M.process(payload(events=[ev(entry="4150.00")]))
    ok(not any(s[1] == 10 for s in sent) and len(MON.s["queue"]) == 1, "connect error after inline retries → queued")
    real_now = MON.now
    MON.now = lambda: real_now() + 120
    sent.clear(); await MON.process_queue()
    MON.now = real_now
    ok([s[1] for s in sent if s[0] == "photo"] == [10] and not MON.s["queue"]
       and MON.s["days"][MON._day()].get("retried_ok") == 1, "queued message delivered on retry")

    # --- жауап келмесе (хабар жетуі мүмкін) қайталанбайды
    FAIL[10] = [TimedOut("Timed out")]
    sent.clear(); await M.process(payload(events=[ev(entry="4140.00")]))
    ok(not any(s[1] == 10 for s in sent) and len(MON.s["queue"]) == 1 and MON.s["queue"][0]["d"].get("_resent"),
       "timeout: not resent at once, queued for later with a resend mark")
    MON.now = lambda: real_now() + 130
    sent.clear(); await MON.process_queue()
    MON.now = real_now
    ok([s[1] for s in sent if s[0] == "photo"] == [10] and sent[0][2].startswith("🔁"),
       "timed-out message resent later and marked «🔁 Қайта жіберілді»")

    # --- TradingView үнсіздігі (уақытты жалған қоямыз)
    notes = []

    async def fake_notify(text):
        notes.append(text)
    MON.notify = fake_notify
    clock = [ts(2026, 11, 18, 10, 0)]          # сәрсенбі
    MON.now = lambda: clock[0]
    MON.started = clock[0] - 86400
    MON.s["baseline"] = clock[0] - 86400
    MON.s["last_webhook"] = clock[0]
    MON.s["last_by_market"] = {m: clock[0] for m in M.MARKETS}
    MON.s["incidents"] = {}
    clock[0] += 60 * 60
    await MON.check_tv()
    ok(not notes, "60 min of silence on a weekday: no alarm yet")
    clock[0] += 40 * 60
    await MON.check_tv()
    ok(len(notes) == 1 and "сигнал келмеді" in notes[0], "100 min of silence on a weekday → alarm")
    await MON.check_tv()
    ok(len(notes) == 1, "alarm is not repeated every minute")
    MON.webhook(["XAUUSD"])
    await MON.check_tv()
    ok(len(notes) == 2 and "қайта келе бастады" in notes[1], "recovery message when signals return")

    # демалыс: 5 сағат үнсіздік қалыпты
    notes.clear()
    clock[0] = ts(2026, 11, 21, 15, 0)        # сенбі
    MON.s["last_webhook"] = clock[0] - 5 * 3600
    MON.s["last_by_market"] = {m: clock[0] - 5 * 3600 for m in M.MARKETS}
    await MON.check_tv()
    ok(not notes, "5 h silence on Saturday is normal")
    clock[0] = ts(2026, 11, 21, 23, 0)
    await MON.check_tv()
    ok(any("сигнал келмеді" in n for n in notes), "9 h silence on Saturday (BTC) → alarm")

    # бір нарық үнсіз: сейсенбі, GER40 15 ашық сағаттан бері жоқ, қалғаны бар
    notes.clear(); MON.s["incidents"] = {}
    clock[0] = ts(2026, 11, 24, 12, 0)        # сейсенбі
    MON.s["last_webhook"] = clock[0] - 60
    MON.s["last_by_market"] = {m: clock[0] - 600 for m in M.MARKETS}
    MON.s["last_by_market"]["GER40"] = clock[0] - 15 * 3600
    await MON.check_tv()
    ok(len(notes) == 1 and "GER40" in notes[0], f"one silent market → alarm for that market: {notes}")
    # жексенбіден кейін дүйсенбі таңы: жұмадан бері сигнал жоқ, бірақ нарық жабық болған уақыт есептелмейді
    notes.clear(); MON.s["incidents"] = {}
    clock[0] = ts(2026, 11, 22, 23, 30)       # жексенбі 23:30 UTC, нарық 1,5 сағ ашық
    MON.s["last_webhook"] = ts(2026, 11, 22, 23, 0)
    MON.s["last_by_market"] = {m: ts(2026, 11, 20, 20, 30) for m in M.MARKETS}
    MON.s["last_by_market"]["BTCUSD"] = clock[0] - 600
    await MON.check_tv()
    ok(not notes, "weekend closure time is not counted as silence")

    # --- жеткізу қатесі көбейсе
    notes.clear(); MON.s["incidents"] = {}
    MON._fh = [clock[0]] * 3
    await MON.check_failures()
    ok(len(notes) == 1 and "жетпеді" in notes[0], "3 failed deliveries in an hour → alarm")

    # --- екінші бот құласа
    from aiohttp import web
    from aiohttp.test_utils import TestServer
    state = {"code": 503}

    async def peer_health(request):
        return web.json_response({"status": "x"}, status=state["code"])
    app = web.Application(); app.router.add_get("/health", peer_health)
    srv = TestServer(app); await srv.start_server()
    MON.peer_url = str(srv.make_url("/health")); MON.peer_name = "GENESIS FLOW BOT"
    notes.clear(); MON.s["incidents"] = {}; MON.peer_fail = 0
    for _ in range(3):
        await MON.check_peer()
    ok(len(notes) == 1 and "GENESIS FLOW BOT" in notes[0], "peer down 3 checks → alarm")
    state["code"] = 200
    await MON.check_peer()
    ok(len(notes) == 2 and "қайта жұмыс" in notes[1], "peer recovery message")
    await srv.close()
    MON.peer_url = ""

    # --- күнделікті есеп
    notes.clear()
    clock[0] = ts(2026, 11, 25, 4, 5)          # 09:05 Алматы
    yday = "2026-11-24"
    MON.s["days"][yday] = {"webhooks": 120, "signals": 80, "delivered": 230, "failed": 1, "dup_signals": 2}
    MON.s["report_day"] = None
    await MON.daily_report()
    ok(len(notes) == 1 and "24.11.2026" in notes[0] and "230" in notes[0], "daily report at 09:00 Almaty")
    await MON.daily_report()
    ok(len(notes) == 1, "daily report only once")
    MON.now = real_now

    # --- админ панелі, /status және /health
    await cb(1, "a:mon")
    ok("Мониторинг" in edits[-1][2], "admin panel monitoring screen")
    real2 = MON.now
    clock2 = ts(2026, 11, 24, 12, 0)
    MON.now = lambda: clock2
    MON.s["last_webhook"] = clock2 - 60
    MON.s["last_by_market"] = {m: clock2 - 600 for m in M.MARKETS}
    MON.s["last_by_market"]["GER40"] = clock2 - 15 * 3600
    await cb(1, "a:monm")
    kbd = [b.text for r in edits[-1][3].inline_keyboard for b in r]
    ok("🔴 GER40" in kbd and "🟢 XAUUSD" in kbd and "🟢 XAUUSD (OANDA)" in kbd, f"market buttons: {kbd}")
    MON.s["last_by_stream"] = {k: clock2 - 900 for k in MON.streams}
    await cb(1, "a:mk:XAUUSD_OANDA")
    det = edits[-1][2]
    ok(det.count("🟢 <b>") == 9 and "<b>12м</b>" in det and "<b>1Д</b>" in det, f"OANDA XAUUSD shows 8 green timeframes: {det}")
    await cb(1, "a:mk:GER40")
    ok(edits[-1][2].count("🔴 <b>") == 9, f"silent market: all its timeframes red: {edits[-1][2]}")
    ok("🔴 1 нарықта ақау" in MON.status_text(), "monitoring summary points to the red market")
    MON.now = real2
    sent.clear(); await msg(10, "/status", M.cmd_status)
    ok(sent == [], "students cannot open /status")
    from aiohttp.test_utils import TestClient
    async with TestClient(TestServer(M.build_web_app())) as c:
        r = await c.get("/health"); h = await r.json()
        ok(r.status == 200 and "last_webhook_min" in h and "queue" in h, f"/health has monitoring data: {h}")
        body = json.dumps(payload(events=[ev(entry="4130.00")]))
        r = await c.post("/webhook/sweep", data=body, headers={"X-Real-IP": "52.89.214.238"})
        ok((await r.json())["status"] == "accepted", "TradingView IP accepted")
        r = await c.post("/webhook/sweep", data=body, headers={"X-Real-IP": "8.8.8.8"})
        ok(r.status == 403, "other IP rejected")
        await asyncio.sleep(0.3)
    MON.polling_ok = lambda: bool(M.tg_app.updater.running)
    M.tg_app.updater.running = False
    ok(M.MON.health()["status"] == "degraded", "/health degraded when polling stopped")
    M.tg_app.updater.running = True

    # --- қате түрлері
    ok(botmon.classify(NetworkError("httpx.ConnectError: ")) == "retry", "classify connect error")
    ok(botmon.classify(TimedOut("Timed out")) == "uncertain", "classify timeout")
    ok(botmon.classify(Forbidden("bot was blocked by the user")) == "permanent", "classify blocked")
    print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")


try:
    asyncio.run(run())
finally:
    shutil.rmtree(DATA, ignore_errors=True)
sys.exit(1 if fails else 0)
