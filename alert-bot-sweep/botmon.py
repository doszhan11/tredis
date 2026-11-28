"""Бот мониторингі (екі ботта бірдей файл).

Не тексереді:
  * TradingView-ден сигнал келмей қалса (alert-тар тоқтаса), бір нарық немесе бір alert
    (мыс. XAUUSD H1/M3) ұзақ үнсіз қалса;
  * хабар біреуге жетпей қалса: желі қатесі болса кейін қайта жібереді, бұғаттаған/ашпаған адамдарды есептейді;
  * бір сигнал қайталанса (бот қайта іске қосылғаннан кейін де) және бір адамға екі рет кетпеуі;
  * Telegram API мен екінші боттың /health-і жауап бере ме;
  * күн сайын админдерге қысқа есеп, админ панелінде «🩺 Мониторинг».
Күйі DATA_DIR/monitor.json файлында сақталады.
"""
import asyncio
import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone

from telegram import LinkPreviewOptions
from telegram.error import BadRequest, Forbidden, NetworkError, RetryAfter, TimedOut

log = logging.getLogger("botmon")

DEDUP_TTL = 48 * 3600          # сигнал мен «кімге жіберілді» жазбалары қанша сақталады
RETRY_STEPS = (60, 180, 600, 1800)   # желі қатесінен кейін қайта жіберу аралықтары (сек)
RETRY_MAX_AGE = 2 * 3600       # бұдан ескі сигнал қайта жіберілмейді
KEEP_DAYS = 14
PERM_MARKERS = ("chat not found", "bot was blocked", "user is deactivated", "bot can't initiate",
                "peer_id_invalid", "chat_id is empty", "have no rights to send", "bot was kicked")


def _env_int(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


# ------------------------------------------------------------------ Telegram қателерін бөлу
def classify(e):
    """'retry' — хабар Telegram-ға жетпеді, қайта жіберуге болады;
    'permanent' — адам ботты бұғаттаған/ашпаған;
    'bad' — хабардың өзі қате (мыс. HTML), қарапайым мәтінмен жіберіп көру керек;
    'uncertain' — сұраныс кеткен, бірақ жауап келмеді (Timed out, Bad Gateway): хабар жетуі де, жетпеуі де мүмкін.
      Бірден қайталанбайды; кезек арқылы кейін «🔁 қайта жіберілді» белгісімен қайта жіберіледі."""
    if e is None:
        return None
    if isinstance(e, RetryAfter):
        return "retry"
    msg = str(e).lower()
    if isinstance(e, Forbidden) or any(m in msg for m in PERM_MARKERS):
        return "permanent"
    if isinstance(e, BadRequest):
        return "bad"
    cause = type(e.__cause__).__name__ if e.__cause__ is not None else ""
    if cause in ("ConnectError", "ConnectTimeout", "PoolTimeout") or "connecterror" in msg or "pool timeout" in msg:
        return "retry"
    if isinstance(e, (TimedOut, NetworkError)):
        return "uncertain"
    return "uncertain"


async def tg_call(fn, tries=4):
    """Telegram-ға сұраныс: тек хабар жетпегені анық болса ғана қайталайды (екі рет кетпеуі үшін)."""
    for i in range(tries):
        try:
            return await fn()
        except RetryAfter as e:
            if i == tries - 1:
                raise
            await asyncio.sleep(float(getattr(e, "retry_after", 1)) + 0.5)
        except Exception as e:
            if classify(e) != "retry" or i == tries - 1:
                raise
            await asyncio.sleep(1.5 * (i + 1))


# ------------------------------------------------------------------ нарық уақыты
def fx_open(ts):
    """Форекс нарығы ашық па (UTC). Жұма 21:00 – жексенбі 22:00 жабық деп есептеледі."""
    t = datetime.fromtimestamp(ts, timezone.utc)
    wd, h = t.weekday(), t.hour + t.minute / 60
    if wd == 5:
        return False
    if wd == 4 and h >= 21:
        return False
    if wd == 6 and h < 22:
        return False
    return True


def open_minutes(a, b, always=False):
    """a мен b аралығында нарық ашық болған минуттар."""
    if b <= a:
        return 0.0
    if always:
        return (b - a) / 60
    step, total, t = 300, 0.0, a
    b = min(b, a + 21 * 86400)
    while t < b:
        nxt = min(t + step, b)
        if fx_open(t):
            total += (nxt - t) / 60
        t = nxt
    return total


def dur(minutes):
    m = int(round(minutes))
    if m < 60:
        return f"{m} мин"
    h, m = divmod(m, 60)
    if h < 48:
        return f"{h} сағ {m} мин" if m else f"{h} сағ"
    d, h = divmod(h, 24)
    return f"{d} күн {h} сағ"


# ------------------------------------------------------------------ монитор
class BotMonitor:
    def __init__(self, name, data_dir, tz, *, markets=(), streams=(), stream_label=str, stream_alerts=True,
                 always_open=("BTCUSD",), market_label=str,
                 get_bot=None, alert_ids=None, name_of=None, resend=None, peer_url="", peer_name="",
                 now=None):
        self.name = name
        self.path = os.path.join(data_dir, "monitor.json")
        self.tz = tz
        self.markets = list(markets)
        self.streams = list(streams)       # жеке alert-тар, кілті "НАРЫҚ қосымша" (мыс. "XAUUSD 60/3")
        self.stream_label = stream_label
        # True: әр stream өз alert-ы (тоқтаса бөлек ескертеміз). False: тек көрсету үшін (Sweep-те бір alert барлық TF-ті қамтиды)
        self.stream_alerts = stream_alerts
        self.always_open = set(always_open)
        self.label = market_label
        self.get_bot = get_bot
        self.alert_ids = alert_ids or (lambda: [])
        self.name_of = name_of or (lambda uid: str(uid))
        self.resend = resend
        self.peer_url = os.environ.get("PEER_HEALTH_URL", peer_url).strip()
        self.peer_name = os.environ.get("PEER_NAME", peer_name).strip() or "екінші бот"
        self.now = now or time.time
        self.silence_min = _env_int("MON_SILENCE_MIN", 90)
        self.weekend_silence_min = _env_int("MON_WEEKEND_SILENCE_MIN", 480)
        self.market_silence_h = _env_int("MON_MARKET_SILENCE_H", 14)
        self.stream_silence_h = _env_int("MON_STREAM_SILENCE_H", 24)
        self.report_hour = _env_int("MON_REPORT_HOUR", 9)
        ids = [x for x in os.environ.get("MON_CHAT_IDS", "").replace(" ", "").split(",") if x.isdigit()]
        self.chat_override = [int(x) for x in ids]
        self.enabled = os.environ.get("MON_ENABLED", "1") != "0"
        self.dirty = False
        self.started = self.now()
        self.tg_fail = 0
        self.peer_fail = 0
        self.peer_last = None
        self.polling_ok = lambda: True
        self._task = None
        self._fh = []
        self.s = self._load()

    # ---------------- storage
    def _load(self):
        s = {}
        try:
            with open(self.path, encoding="utf-8") as f:
                s = json.load(f)
        except FileNotFoundError:
            pass
        except Exception as e:
            log.warning("monitor.json оқылмады: %s", e)
        for k, v in (("last_webhook", None), ("last_by_market", {}), ("last_by_stream", {}), ("silent_streams", {}), ("sig", {}), ("sent", {}), ("queue", []),
                     ("days", {}), ("perm", {}), ("recent", []), ("incidents", {}), ("report_day", None),
                     ("baseline", None)):
            s.setdefault(k, v)
        if not s["baseline"]:
            s["baseline"] = self.now()
        return s

    def save(self, force=False):
        if not (self.dirty or force):
            return
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.s, f, ensure_ascii=False)
            os.replace(tmp, self.path)
            self.dirty = False
        except Exception as e:
            log.warning("monitor.json жазылмады: %s", e)

    def _day(self, ts=None):
        return datetime.fromtimestamp(ts or self.now(), self.tz).strftime("%Y-%m-%d")

    def inc(self, k, n=1, ts=None):
        d = self.s["days"].setdefault(self._day(ts), {})
        d[k] = d.get(k, 0) + n
        self.dirty = True

    # ---------------- кіріс сигналдар
    def webhook(self, markets=()):
        t = self.now()
        self.s["last_webhook"] = t
        for m in markets:
            self.s["last_by_market"][m] = t
        self.inc("webhooks")

    def stream_seen(self, key):
        self.s["last_by_stream"][key] = self.now()
        self.dirty = True

    def first_seen(self, key):
        """Сигнал бірінші рет келді ме. Қайталанса False (бот қайта іске қосылса да есте сақталады)."""
        t = self.now()
        if key in self.s["sig"] and t - self.s["sig"][key] < DEDUP_TTL:
            self.inc("dup_signals")
            return False
        self.s["sig"][key] = t
        self.inc("signals")
        return True

    def was_sent(self, key, uid):
        return str(uid) in self.s["sent"].get(key, {})

    def mark_sent(self, key, uid):
        self.s["sent"].setdefault(key, {})[str(uid)] = self.now()
        self.s["perm"].pop(str(uid), None)
        self.dirty = True

    # ---------------- жеткізу
    async def dispatch(self, key, label, d, targets, send_one, pause=0.04):
        """Әр адамға бір рет жібереді, нәтижесін жазады. send_one(uid) -> None немесе қате."""
        ok = fail = 0
        for uid in targets:
            if self.was_sent(key, uid):
                self.inc("dup_users")
                continue
            err = await send_one(uid)
            if self.after_send(key, d, uid, err, attempt=0):
                ok += 1
            else:
                fail += 1
            if pause:
                await asyncio.sleep(pause)
        self.record(label, len(targets), ok, fail)
        return ok, fail

    def record(self, label, n, ok=0, fail=0):
        self.s["recent"].append({"t": self.now(), "label": label, "n": n, "ok": ok, "fail": fail})
        self.s["recent"] = self.s["recent"][-30:]
        self.dirty = True
        log.info("signal %s: delivered %d/%d", label, ok, n)

    def after_send(self, key, d, uid, err, attempt):
        if err is None:
            self.mark_sent(key, uid)
            self.inc("delivered")
            if attempt:
                self.inc("retried_ok")
            return True
        kind = classify(err)
        reason = str(err)[:120]
        if kind == "permanent":
            self.s["perm"][str(uid)] = {"t": self.now(), "reason": reason}
            self.inc("perm")
        elif kind == "retry" and attempt < len(RETRY_STEPS):
            self.s["queue"].append({"uid": int(uid), "key": key, "d": d, "attempt": attempt + 1,
                                    "next": self.now() + RETRY_STEPS[attempt], "first": self.now()})
            self.inc("queued")
        elif kind == "uncertain" and attempt < len(RETRY_STEPS):
            # Telegram жауап бермеді: көбіне хабар жетпеген. Кейін «қайта жіберілді» белгісімен жіберіледі,
            # сонда екі рет жетсе де оқушы мұның қайталау екенін көреді.
            d2 = dict(d, _resent=True)
            self.s["queue"].append({"uid": int(uid), "key": key, "d": d2, "attempt": attempt + 1,
                                    "next": self.now() + max(120, RETRY_STEPS[attempt]), "first": self.now()})
            self.inc("uncertain")
        else:
            self.inc("failed")
            self._fails_hour().append(self.now())
        log.warning("deliver %s (%s, attempt %d): %s", uid, kind, attempt, reason)
        self.dirty = True
        return False

    def _fails_hour(self):
        self._fh = [t for t in self._fh if self.now() - t < 3600]
        return self._fh

    async def process_queue(self):
        if not self.s["queue"] or not self.resend:
            return
        t = self.now()
        due = [q for q in self.s["queue"] if q["next"] <= t]
        self.s["queue"] = [q for q in self.s["queue"] if q["next"] > t]
        for q in due:
            if self.was_sent(q["key"], q["uid"]):
                continue
            if t - q["first"] > RETRY_MAX_AGE:
                self.inc("failed")
                self._fails_hour().append(t)
                continue
            try:
                err = await self.resend(q["uid"], q["d"])
            except Exception as e:
                err = e
            self.after_send(q["key"], q["d"], q["uid"], err, attempt=q["attempt"])
        self.dirty = True

    # ---------------- админге хабар
    def recipients(self):
        return self.chat_override or sorted(set(int(x) for x in self.alert_ids()))

    async def notify(self, text):
        bot = self.get_bot() if self.get_bot else None
        if not bot:
            log.warning("monitor: %s", text)
            return
        for uid in self.recipients():
            try:
                await tg_call(lambda: bot.send_message(chat_id=uid, text=text, parse_mode="HTML",
                                                       link_preview_options=LinkPreviewOptions(is_disabled=True)))
            except Exception as e:
                log.info("monitor notify fail %s: %s", uid, e)

    async def incident(self, kind, active, on_text, off_text, renotify_h=6):
        inc = self.s["incidents"]
        t = self.now()
        cur = inc.get(kind)
        if active:
            if not cur:
                inc[kind] = {"since": t, "notified": t}
                self.inc("incidents")
                self.dirty = True
                await self.notify(on_text)
            elif t - cur["notified"] > renotify_h * 3600:
                cur["notified"] = t
                self.dirty = True
                await self.notify(on_text)
        elif cur:
            inc.pop(kind, None)
            self.dirty = True
            if off_text:
                await self.notify(off_text.format(dur=dur((t - cur["since"]) / 60)))

    # ---------------- тексерулер
    def silence_state(self):
        t = self.now()
        last = self.s["last_webhook"] or max(self.s["baseline"], self.started)
        if fx_open(t):
            gap = open_minutes(last, t)
            return gap >= self.silence_min, gap
        gap = (t - last) / 60
        return gap >= self.weekend_silence_min, gap

    def silent_markets(self):
        t = self.now()
        out = []
        base = max(self.s["baseline"], self.started)
        for m in self.markets:
            always = str(m).split("_")[0] in self.always_open
            if not always and not fx_open(t):
                continue
            last = self.s["last_by_market"].get(m) or base
            gap = open_minutes(last, t, always=always)
            if gap >= self.market_silence_h * 60:
                out.append((m, gap))
        return out

    def silent_streams(self):
        if not self.stream_alerts:
            return []
        t = self.now()
        base = max(self.s["baseline"], self.started)
        out = []
        for k in self.streams:
            always = k.split(" ")[0].split("_")[0] in self.always_open
            if not always and not fx_open(t):
                continue
            gap = open_minutes(self.s["last_by_stream"].get(k) or base, t, always=always)
            if gap >= self.stream_silence_h * 60:
                out.append((k, gap))
        return out

    async def check_streams(self, skip_markets=()):
        """Жеке alert үнсіз қалса (TradingView оны «error»-мен тоқтатса) — бір хабармен ескертеді."""
        if not self.streams or not self.stream_alerts:
            return
        t = self.now()
        cur = {k: g for k, g in self.silent_streams() if k.split(" ")[0] not in skip_markets}
        known = self.s["silent_streams"]
        new = [k for k in cur if k not in known]
        back = [k for k in known if k not in cur and k.split(" ")[0] not in skip_markets]
        if new:
            names = ", ".join(self.stream_label(k) for k in new)
            await self.notify(
                f"⚠️ <b>{self.name}</b>: мына alert-тардан {self.stream_silence_h} сағаттан астам сигнал жоқ "
                f"(нарық ашық уақыт есебімен): {names}.\n"
                "TradingView → Оповещения бөлімінде бұл alert-тар «Остановлено» болып тұрмағанын тексеріп, "
                "тоқтаса қайта іске қосыңыз (Перезапустить).")
            for k in new:
                known[k] = {"since": t, "notified": t}
            self.inc("incidents")
        if back:
            await self.notify(f"✅ <b>{self.name}</b>: бұл alert-тардан сигнал қайта келді: "
                              + ", ".join(self.stream_label(k) for k in back) + ".")
            for k in back:
                known.pop(k, None)
        old = [k for k in cur if k in known and t - known[k]["notified"] > 24 * 3600]
        if old:
            await self.notify(f"⚠️ <b>{self.name}</b>: бұл alert-тар әлі де үнсіз: "
                              + ", ".join(self.stream_label(k) for k in old) + ".")
            for k in old:
                known[k]["notified"] = t
        if new or back or old:
            self.dirty = True

    async def check_tv(self):
        silent, gap = self.silence_state()
        await self.incident(
            "tv_silence", silent,
            f"⚠️ <b>{self.name}</b>: TradingView-ден {dur(gap)} бойы бірде-бір сигнал келмеді.\n"
            "TradingView → Оповещения бөлімінде alert-тар «Активно» екенін тексеріңіз.",
            f"✅ <b>{self.name}</b>: TradingView сигналдары қайта келе бастады (үзіліс {{dur}}).")
        # Жалпы үнсіздік кезінде әр нарық бойынша бөлек хабар жіберілмейді
        if silent:
            return
        sm = dict(self.silent_markets())
        await self.check_streams(skip_markets=set(sm))
        for m in self.markets:
            if f"mk:{m}" not in self.s["incidents"] and m not in sm:
                continue
            await self.incident(
                f"mk:{m}", m in sm,
                f"⚠️ <b>{self.name}</b>: {self.label(m)} нарығынан {dur(sm.get(m, 0))} бойы сигнал жоқ "
                "(нарық ашық уақыт есебімен). Сол нарықтың TradingView alert-ы тоқтап қалмағанын тексеріңіз.",
                f"✅ <b>{self.name}</b>: {self.label(m)} нарығынан сигнал қайта келді.", renotify_h=12)

    async def check_failures(self):
        n = len(self._fails_hour())
        await self.incident(
            "deliver_fail", n >= 3,
            f"⚠️ <b>{self.name}</b>: соңғы бір сағатта {n} хабар қайталап жіберілсе де жетпеді. "
            "Telegram-мен байланыс немесе сервер жағын тексеру керек.",
            f"✅ <b>{self.name}</b>: хабар жеткізу қалпына келді.", renotify_h=3)

    async def check_telegram(self):
        bot = self.get_bot() if self.get_bot else None
        if not bot:
            return
        try:
            await asyncio.wait_for(bot.get_me(), 20)
            if self.tg_fail >= 3:
                await self.notify(f"✅ <b>{self.name}</b>: Telegram API-мен байланыс қайта қалпына келді.")
            self.tg_fail = 0
        except Exception as e:
            self.tg_fail += 1
            log.warning("telegram get_me fail %d: %s", self.tg_fail, e)

    async def check_peer(self):
        if not self.peer_url:
            return
        reason = None
        try:
            import aiohttp
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as s:
                async with s.get(self.peer_url) as r:
                    body = await r.text()
                    if r.status != 200:
                        reason = f"HTTP {r.status}: {body[:120]}"
                    self.peer_last = body[:300]
        except Exception as e:
            reason = f"{type(e).__name__}: {e}"[:150]
        self.peer_fail = self.peer_fail + 1 if reason else 0
        await self.incident(
            "peer_down", self.peer_fail >= 3,
            f"🔴 <b>{self.peer_name}</b> жауап бермей тұр ({reason}).\nRailway-де сол боттың күйін тексеріңіз.",
            f"✅ <b>{self.peer_name}</b> қайта жұмыс істеп тұр (үзіліс {{dur}}).", renotify_h=2)

    def healthy(self):
        return self.tg_fail < 3 and self.polling_ok()

    def health(self):
        last = self.s["last_webhook"]
        today = self.s["days"].get(self._day(), {})
        return {
            "status": "alive" if self.healthy() else "degraded",
            "telegram_ok": self.tg_fail < 3,
            "polling_ok": bool(self.polling_ok()),
            "last_webhook_min": round((self.now() - last) / 60) if last else None,
            "queue": len(self.s["queue"]),
            "today": {k: today.get(k, 0) for k in ("webhooks", "signals", "delivered", "failed", "perm", "dup_signals")},
        }

    # ---------------- есептер
    def _cleanup(self):
        t = self.now()
        self.s["sig"] = {k: v for k, v in self.s["sig"].items() if t - v < DEDUP_TTL}
        self.s["sent"] = {k: v for k, v in self.s["sent"].items() if k in self.s["sig"]}
        keep = sorted(self.s["days"])[-KEEP_DAYS:]
        self.s["days"] = {k: self.s["days"][k] for k in keep}
        self.s["perm"] = {k: v for k, v in self.s["perm"].items() if t - v["t"] < 14 * 86400}
        self.dirty = True

    def day_lines(self, day):
        d = self.s["days"].get(day, {})
        g = d.get
        lines = [f"TradingView хабарлары: {g('webhooks', 0)}",
                 f"Жаңа сигнал: {g('signals', 0)} (қайталанып келіп, өткізілмегені: {g('dup_signals', 0)})",
                 f"Оқушыларға жеткені: {g('delivered', 0)}"]
        if g("retried_ok"):
            lines.append(f"• оның ішінде қайта жіберіп жеткізілгені: {g('retried_ok')}")
        if g("dup_users"):
            lines.append(f"Екінші рет жіберілмей тоқтатылғаны: {g('dup_users')}")
        if g("failed"):
            lines.append(f"❗ Жетпегені (желі қатесі): {g('failed')}")
        if g("uncertain"):
            lines.append(f"❔ Telegram жауап бермеген, кейін қайта жіберілгені: {g('uncertain')}")
        if g("perm"):
            lines.append(f"🚫 Ботты бұғаттаған/ашпаған адамдарға: {g('perm')}")
        if g("incidents"):
            lines.append(f"⚠️ Ақау хабарламалары: {g('incidents')}")
        return lines

    def perm_lines(self):
        out = []
        for uid, v in sorted(self.s["perm"].items(), key=lambda x: -x[1]["t"])[:15]:
            r = v["reason"].lower()
            why = "бұғаттаған" if "blocked" in r or "forbidden" in r else "ботты ашпаған" if "not found" in r else v["reason"][:40]
            out.append(f"• {self.name_of(uid)} — {why}")
        return out

    async def daily_report(self):
        now = datetime.fromtimestamp(self.now(), self.tz)
        if now.hour < self.report_hour:
            return
        yday = (now - timedelta(days=1)).strftime("%Y-%m-%d")
        if self.s["report_day"] == yday:
            return
        self.s["report_day"] = yday
        self.dirty = True
        if yday not in self.s["days"]:
            return
        shown = datetime.strptime(yday, "%Y-%m-%d").strftime("%d.%m.%Y")
        parts = [f"📋 <b>{self.name}</b> · күнделікті есеп ({shown})", ""] + self.day_lines(yday)
        pl = self.perm_lines()
        if pl:
            parts += ["", "Хабар жетпейтін адамдар:"] + pl
        await self.notify("\n".join(parts))

    def market_rows(self):
        """Әр нарықтың күйі: (белгі, мәтін). 🔴 — сигнал жоқ немесе бір alert үнсіз, ⚪ — нарық жабық."""
        t = self.now()
        silent_m = dict(self.silent_markets())
        silent_s = dict(self.silent_streams()) if self.streams else {}
        rows = []
        for m in self.markets:
            always = str(m).split("_")[0] in self.always_open
            last = self.s["last_by_market"].get(m)
            ago = f"соңғы сигнал {dur((t - last) / 60)} бұрын" if last else "әлі сигнал жоқ"
            mine = [k for k in self.streams if k.split(" ")[0] == m] if self.stream_alerts else []
            bad = [k for k in mine if k in silent_s]
            parts = [ago]
            if mine:
                parts.append(f"alert {len(mine) - len(bad)}/{len(mine)}")
            if m in silent_m:
                icon = "🔴"
                parts.append(f"{dur(silent_m[m])} бойы сигнал жоқ")
            elif bad:
                icon = "🔴"
                parts.append("үнсіз: " + ", ".join(self.stream_label(k).rsplit(" ", 1)[1] for k in bad))
            elif not always and not fx_open(t):
                icon = "⚪"
                parts.append("нарық жабық")
            else:
                icon = "🟢"
            rows.append((icon, f"{icon} <b>{self.label(m)}</b> · " + " · ".join(parts)))
        return rows

    def market_buttons(self):
        """Админ панеліндегі нарық батырмалары: (мәтін, нарық кілті)."""
        return [(f"{icon} {self.label(m)}", m) for m, (icon, _) in zip(self.markets, self.market_rows())]

    def markets_text(self):
        rows = self.market_rows()
        red = [m for m, (i, _) in zip(self.markets, rows) if i == "🔴"]
        what = "alert-тары (таймфреймдері)" if self.stream_alerts else "таймфреймдері"
        lines = [f"📊 <b>Нарықтар · {self.name}</b>", "",
                 "🟢 жұмыс істеп тұр · 🔴 ақау бар · ⚪ нарық жабық", "",
                 f"Нарықты басыңыз — оның {what} жеке көрсетіледі."]
        if red:
            lines += ["", "🔴 Ақау: " + ", ".join(self.label(m) for m in red) + ". Админдерге хабар да жіберілді."]
        else:
            lines += ["", "Бәрі жасыл."]
        return "\n".join(lines)

    def market_detail(self, m):
        t = self.now()
        rows = dict(zip(self.markets, self.market_rows()))
        icon, line = rows.get(m, ("⚪", f"⚪ {m}"))
        silent_m = dict(self.silent_markets())
        silent_s = dict(self.silent_streams())
        closed = str(m).split("_")[0] not in self.always_open and not fx_open(t)
        out = [line, ""]
        mine = [k for k in self.streams if k.split(" ")[0] == m]
        for k in mine:
            last = self.s["last_by_stream"].get(k)
            ago = f"соңғы сигнал {dur((t - last) / 60)} бұрын" if last else "мониторинг қосылғалы сигнал болған жоқ"
            if self.stream_alerts:
                bad = k in silent_s
            else:
                bad = m in silent_m
            ic = "🔴" if bad else ("⚪" if closed else "🟢")
            tf = self.stream_label(k).rsplit(" ", 1)[1]
            txt = f"{ic} <b>{tf}</b> · {ago}"
            if bad:
                gap = silent_s.get(k) or silent_m.get(m) or 0
                txt += f"\n      ↳ {dur(gap)} бойы сигнал жоқ: TradingView-де alert тоқтаған болуы мүмкін"
            out.append(txt)
        if not mine:
            out.append("Бұл нарық бойынша таймфрейм деректері жоқ.")
        if not self.stream_alerts and mine:
            out += ["", "<i>Бұл нарықта бір alert барлық таймфреймді қамтиды: ол тоқтаса, бәрі қызыл болады.</i>"]
        return "\n".join(out)

    def status_text(self):
        t = self.now()
        up = dur((t - self.started) / 60)
        last = self.s["last_webhook"]
        silent, gap = self.silence_state()
        lines = [f"🩺 <b>Мониторинг · {self.name}</b>", "",
                 f"Бот: {'🟢' if self.healthy() else '🔴'} жұмыс істеп тұр (соңғы қосылғаннан бері {up})",
                 f"Telegram API: {'🟢' if self.tg_fail < 3 else '🔴 жауап жоқ'}",
                 "TradingView: " + (f"{'⚠️' if silent else '🟢'} соңғы сигнал {dur((t - last) / 60)} бұрын" if last
                                    else "әлі сигнал келген жоқ") + ("" if fx_open(t) else " (форекс жабық)")]
        rows = self.market_rows()
        red = [r for i, r in rows if i == "🔴"]
        lines.append("Нарықтар: " + (f"🟢 {sum(1 for i, _ in rows if i != '🔴')}/{len(rows)} жақсы" if not red else
                                     f"🔴 {len(red)} нарықта ақау, «📊 Нарықтар» батырмасын басыңыз"))
        if self.streams and self.stream_alerts:
            ss = self.silent_streams()
            lines.append(f"Alert-тар ({len(self.streams)}): " + ("🟢 бәрі сигнал беріп тұр" if not ss else
                         f"⚠️ {self.stream_silence_h} сағаттан бері үнсіз: " + ", ".join(self.stream_label(k) for k, _ in ss[:15])))
        if self.peer_url:
            lines.append(f"{self.peer_name}: " + ("🟢 жауап беріп тұр" if self.peer_fail == 0 else f"🔴 {self.peer_fail} рет жауап бермеді"))
        lines.append(f"Қайта жіберу кезегі: {len(self.s['queue'])}")
        lines += ["", "<b>Бүгін:</b>"] + self.day_lines(self._day())
        rec = self.s["recent"][-8:]
        if rec:
            lines += ["", "<b>Соңғы сигналдар:</b>"]
            for r in reversed(rec):
                tm = datetime.fromtimestamp(r["t"], self.tz).strftime("%d.%m %H:%M")
                if r["n"] == 0:
                    lines.append(f"▫️ {tm} {r['label']} → бұл сигналға жазылған оқушы жоқ")
                else:
                    mark = "✅" if r["fail"] == 0 else "❗"
                    lines.append(f"{mark} {tm} {r['label']} → {r['ok']}/{r['n']}")
        pl = self.perm_lines()
        if pl:
            lines += ["", "<b>Хабар жетпейтін адамдар:</b>"] + pl
        return "\n".join(lines)

    # ---------------- негізгі цикл
    async def tick(self, n):
        await self.process_queue()
        if n % 5 == 0:
            await self.check_telegram()
            await self.check_peer()
        await self.check_tv()
        await self.check_failures()
        await self.daily_report()
        if n % 60 == 0:
            self._cleanup()
        self.save()

    async def run(self):
        if not self.enabled:
            return
        n = 0
        await asyncio.sleep(30)
        while True:
            try:
                await self.tick(n)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("monitor tick failed")
            n += 1
            await asyncio.sleep(60)

    def start(self):
        if self.enabled and not self._task:
            self._task = asyncio.get_running_loop().create_task(self.run())
        return self._task

    async def stop(self):
        if self._task:
            self._task.cancel()
        self.save(force=True)
