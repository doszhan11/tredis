"""GENESIS FLOW ботының тесті. Нақты токенсіз, жалған Telegram ботпен жұмыс істейді.
Іске қосу:  venv/bin/python -I tests/harness.py
"""
import asyncio, json, os, shutil, sys, tempfile
from datetime import datetime, timezone
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = tempfile.mkdtemp(prefix="flowtest_")
os.environ.update(DATA_DIR=DATA, BOT_TOKEN="123:FAKE", OWNER_ID="1", WEBHOOK_SECRET="s3cret", PEER_HEALTH_URL="")
sys.path.insert(0, ROOT)
import main as M
import botmon
from telegram.error import Forbidden, NetworkError, TimedOut

sent, edits = [], []
FAIL = {}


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


def user(uid):
    return SimpleNamespace(id=uid, full_name=f"User {uid}", first_name="User", username=f"u{uid}")


async def msg(uid, text, cmd=None, ud=None):
    ud = {} if ud is None else ud

    async def reply_text(t, reply_markup=None, **k):
        sent.append(("msg", uid, t, reply_markup))
    upd = SimpleNamespace(effective_user=user(uid), message=SimpleNamespace(text=text, reply_text=reply_text),
                          effective_chat=SimpleNamespace(id=uid))
    await (cmd or M.on_text)(upd, SimpleNamespace(bot=bot, user_data=ud))
    return ud


async def cb(uid, data, ud=None):
    async def answer(*a, **k): pass

    async def emt(text, reply_markup=None, **k): edits.append((uid, data, text, reply_markup))
    q = SimpleNamespace(data=data, from_user=user(uid), answer=answer, edit_message_text=emt,
                        message=SimpleNamespace(text="old"))
    await M.on_cb(SimpleNamespace(callback_query=q, effective_user=user(uid)),
                  SimpleNamespace(bot=bot, user_data={} if ud is None else ud))


def sig(**kw):
    d = {"src": "GENESIS", "symbol": "XAUUSD", "tickerid": "FOREXCOM:XAUUSD", "event": "MSS", "kind": "Sweep",
         "dir": "LONG", "sweep_tf": "3", "mss_tf": "3", "level": "4010.5", "mss_level": "4014.2", "stop": "4008.1",
         "entry": "4015.0", "tp1": "4018", "tp2": "4021", "tp3": "4024", "tp4": "4027", "time": "15.11.2026 19:00"}
    d.update(kw)
    return d


def ts(*a):
    return datetime(*a, tzinfo=timezone.utc).timestamp()


async def run():
    M.users.update(M.rj("users.json", {}))
    await msg(1, "/start", M.cmd_start)
    ok(M.is_owner(1) and M.U(1)["status"] == "active", "owner record created")
    for uid in (10, 11):
        ud = await msg(uid, "/start", M.cmd_start)
        await msg(uid, f"Student {uid}", ud=ud)
        await cb(1, f"ap:{uid}")
        await msg(uid, f"@tv_{uid}")
        await cb(1, f"ok:{uid}")
    ok(all(M.U(u)["status"] == "active" for u in (10, 11)), "two students active")
    ok(M.P(10)["markets"] == ["XAUUSD"] and M.P(10)["events"] == "MSS", "default prefs: XAUUSD MSS 3m")

    sent.clear(); await M.process(sig())
    ok(sorted(s[1] for s in sent if s[0] == "photo") == [10, 11], f"MSS 3m delivered: {[(s[0], s[1]) for s in sent]}")
    sent.clear(); await M.process(sig(time="15.11.2026 19:03"))
    ok(sent == [], "same signal with another time is not sent again")
    sent.clear(); await M.process(sig(level="4011.5", time="2026-11-15 19:00", mss_time="2026-11-15 18:51"))
    cap = [s[2] for s in sent if s[0] == "photo"]
    ok(len(cap) == 2 and "MSS свечасы: <b>18:51</b>" in cap[0], f"MSS candle time shown: {cap[:1]}")
    sent.clear(); await M.process(sig(level="4012.5", time="2026-11-16 00:00", mss_time="2026-11-15 23:57"))
    cap = [s[2] for s in sent if s[0] == "photo"]
    ok(cap and "MSS свечасы: <b>2026-11-15 23:57</b>" in cap[0], "MSS time keeps the date when the day differs")
    sent.clear(); await M.process(sig(event="SWEEP", entry="", mss_level=""))
    ok(sent == [], "SWEEP event skipped for MSS-only users")
    sent.clear(); await M.process(sig(symbol="GER40", tickerid="FOREXCOM:GER40"))
    ok(sent == [], "unsubscribed market skipped")

    MON = M.MON
    ok(MON.s["last_by_market"].get("GER40") and MON.s["days"][MON._day()]["webhooks"] == 6, "webhooks and markets tracked")
    MON.save(force=True)
    k = list(MON.s["sig"])[0]
    ok(not botmon.BotMonitor("T", DATA, M.TZ).first_seen(k), "duplicate remembered after restart")

    FAIL[11] = [Forbidden("Forbidden: bot was blocked by the user")]
    sent.clear(); await M.process(sig(level="4001"))
    ok([s[1] for s in sent if s[0] == "photo"] == [10] and "11" in MON.s["perm"], "blocked user recorded")

    FAIL[10] = [NetworkError("httpx.ConnectError: ") for _ in range(4)]
    sent.clear(); await M.process(sig(level="4002"))
    ok(len(MON.s["queue"]) == 1, "connect error → retry queue")
    real = MON.now
    MON.now = lambda: real() + 120
    sent.clear(); await MON.process_queue()
    MON.now = real
    ok([s[1] for s in sent if s[0] == "photo"] == [10] and not MON.s["queue"], "retry delivered")

    FAIL[10] = [TimedOut("Timed out")]
    sent.clear(); await M.process(sig(level="4003"))
    ok(not any(s[1] == 10 for s in sent) and len(MON.s["queue"]) == 1, "timeout: not resent at once, queued")
    MON.now = lambda: real() + 130
    sent.clear(); await MON.process_queue()
    MON.now = real
    ok([s[1] for s in sent if s[0] == "photo"] == [10] and sent[0][2].startswith("🔁"), "timed-out message resent with mark")

    notes = []

    async def fake_notify(t):
        notes.append(t)
    MON.notify = fake_notify
    clock = [ts(2026, 11, 18, 10, 0)]
    MON.now = lambda: clock[0]
    MON.started = MON.s["baseline"] = clock[0] - 86400
    MON.s["last_webhook"] = clock[0]
    MON.s["last_by_market"] = {m: clock[0] for m in M.MARKETS}
    MON.s["incidents"] = {}
    clock[0] += 100 * 60
    await MON.check_tv()
    ok(len(notes) == 1 and "GENESIS FLOW BOT" in notes[0], "100 min weekday silence → alarm")

    # бір alert (XAUUSD H1/M3) тоқтап қалса, қалғандары жұмыс істеп тұрса
    notes.clear(); MON.s["incidents"] = {}; MON.s["silent_streams"] = {}
    clock[0] = ts(2026, 11, 18, 16, 0)
    MON.s["last_webhook"] = clock[0] - 60
    MON.s["last_by_market"] = {m: clock[0] - 60 for m in M.MARKETS}
    MON.s["last_by_stream"] = {k: clock[0] - 600 for k in MON.streams}
    MON.s["last_by_stream"]["XAUUSD 60/3"] = clock[0] - 25 * 3600
    await MON.check_tv()
    ok(len(notes) == 1 and "XAUUSD 1Ч/3м" in notes[0] and "Перезапустить" in notes[0],
       f"one stopped alert (XAUUSD H1/M3) → alarm names it: {notes}")
    await MON.check_tv()
    ok(len(notes) == 1, "stopped-alert alarm not repeated every minute")
    ok("XAUUSD 1Ч/3м" in MON.status_text(), "status screen lists the silent alert")
    btns = dict((m, t) for t, m in MON.market_buttons())
    ok(btns["XAUUSD"] == "🔴 XAUUSD" and btns["EURUSD"] == "🟢 EURUSD", f"market buttons red/green: {btns}")
    det = MON.market_detail("XAUUSD")
    rows = [l for l in det.split("\n")[1:] if l.startswith(("🟢 <b>", "🔴 <b>"))]
    ok(len(rows) == 10 and "🔴 <b>1Ч/3м</b>" in det and "🟢 <b>1Ч/1Ч</b>" in det and "🟢 <b>3м/3м</b>" in det,
       f"XAUUSD screen: 10 timeframe alerts, only 1Ч/3м red: {rows}")
    await cb(1, "a:monm")
    kbd = [b.text for r in edits[-1][3].inline_keyboard for b in r]
    ok("🔴 XAUUSD" in kbd and "🟢 GBPUSD" in kbd, "markets screen shows market buttons")
    await cb(1, "a:mk:XAUUSD")
    ok("🔴 <b>1Ч/3м</b>" in edits[-1][2], "pressing a market opens its timeframes")
    MON.stream_seen("XAUUSD 60/3")
    await MON.check_tv()
    ok(len(notes) == 2 and "қайта келді" in notes[1], "recovery message for the alert")
    # демалыстан кейін (жұма кешінен дүйсенбіге дейін) жалған дабыл жоқ
    notes.clear(); MON.s["silent_streams"] = {}
    clock[0] = ts(2026, 11, 23, 6, 0)          # дүйсенбі 06:00 UTC
    MON.s["last_webhook"] = clock[0] - 60
    MON.s["last_by_market"] = {m: clock[0] - 60 for m in M.MARKETS}
    MON.s["last_by_stream"] = {k: (clock[0] - 600 if k.startswith("BTCUSD") else ts(2026, 11, 20, 20, 0)) for k in MON.streams}
    await MON.check_tv()
    ok(not notes, "weekend gap does not trigger stopped-alert alarms")
    MON.now = real

    await cb(1, "a:mon")
    ok("Мониторинг · GENESIS FLOW BOT" in edits[-1][2], "admin monitoring screen")
    from aiohttp.test_utils import TestClient, TestServer
    srv_app = M.web.Application()
    srv_app.router.add_post("/webhook/{secret}", M.h_webhook)
    srv_app.router.add_get("/health", M.h_health)
    async with TestClient(TestServer(srv_app)) as c:
        r = await c.get("/health"); h = await r.json()
        ok(r.status == 200 and "queue" in h, f"/health: {h}")
        r = await c.post(f"/webhook/{M.WEBHOOK_SECRET}", data=json.dumps(sig(level="3990")))
        ok((await r.json())["status"] == "accepted", "webhook accepted")
        r = await c.post("/webhook/wrong", data="{}")
        ok(r.status == 403, "wrong secret rejected")
        await asyncio.sleep(0.3)
    print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")


try:
    asyncio.run(run())
finally:
    shutil.rmtree(DATA, ignore_errors=True)
sys.exit(1 if fails else 0)
