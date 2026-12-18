import os, re, hmac, json, time, html, hashlib, secrets, sqlite3, threading, urllib.request
from datetime import datetime
from urllib.parse import quote
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Request, Form, UploadFile, File, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse, JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

# ============================================================ CONFIG
DATA_DIR = os.environ.get("DATA_DIR", "./data")
OWNER_LOGIN = os.environ.get("OWNER_LOGIN", "owner").strip().lower()
OWNER_PASSWORD = os.environ.get("OWNER_PASSWORD", "")
MAX_MB = int(os.environ.get("MAX_UPLOAD_MB", "1500"))
SITE_NAME = os.environ.get("SITE_NAME", "GENESIS FLOW")
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
# Ағын/аккаунт өшіру коды тек Railway айнымалысынан алынады. Орнатылмаса, өшіру жабық.
DELETE_CODE = os.environ.get("DELETE_CODE", "").strip()
IDLE = 14 * 86400
ACTIVE_WINDOW = 600
DB_PATH = os.path.join(DATA_DIR, "learn.db")
VID_DIR = os.path.join(DATA_DIR, "videos")
TZ = ZoneInfo("Asia/Almaty")
VIDEO_EXT = {".mp4": "video/mp4", ".m4v": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime"}

DEFAULT_RULES = """## Қалай көру керек
- Сабақтарды тек өз аккаунтыңызбен, өзіңіз ғана көріңіз.
- Бір аккаунтқа бір адам кіреді. Логин мен парольді ешкімге бермеңіз.
- Видео көру үшін заманауи браузер (Chrome, Safari, Edge, Firefox) қолданыңыз.
- Пікірді сабақ бетінің астына жазасыз. Сыпайы болыңыз.

## Қауіпсіздік
- Платформа кіру журналын жүргізеді: құрылғы, браузер, IP-мекенжай және шамамен өңір (қала) сақталады.
- Бір аккаунтқа бірнеше адам немесе бірнеше құрылғы кірсе, админге көрінеді.
- Күдікті жағдайда аккаунт бұғатталады немесе пароль ауыстырылады.
- Видеоның үстінде сіздің логиніңіз бен уақыт жазылған су белгісі көрсетіледі. Жазып алынған материал кімнен шыққаны анықталады.
- Экранды жазып алуға, скриншотқа, видеоны жүктеуге және жүктеп алуға әрекет жасауға тыйым салынады.

## Авторлық құқық
- Платформадағы барлық видеосабақтар мен мақалалар авторлық құқықпен қорғалған.
- Материалдарды көшіруге, жазып алуға, жариялауға, сатуға, үшінші тұлғаларға беруге немесе таратуға рұқсат жоқ.
- Бұзушылық үшін аккаунт ескертусіз жабылады, ал автор Қазақстан Республикасының «Авторлық құқық және сабақтас құқықтар туралы» заңы бойынша құқықтарын қорғауға құқылы.
- Материалдарды тек жеке оқу мақсатында көруге болады.
"""

# ============================================================ DB
SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT, login TEXT UNIQUE NOT NULL, name TEXT NOT NULL DEFAULT '',
  pw_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'student', blocked INTEGER NOT NULL DEFAULT 0,
  lock_device INTEGER NOT NULL DEFAULT 0, accepted_at INTEGER, created_by INTEGER, created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token TEXT UNIQUE NOT NULL, csrf TEXT NOT NULL, device_id TEXT NOT NULL, ua TEXT, ip TEXT, city TEXT, country TEXT,
  created_at INTEGER NOT NULL, last_seen INTEGER NOT NULL, revoked INTEGER NOT NULL DEFAULT 0, forgot INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_s_user ON sessions(user_id);
CREATE TABLE IF NOT EXISTS streams(
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, descr TEXT NOT NULL DEFAULT '',
  created_by INTEGER, created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS enroll(
  stream_id INTEGER NOT NULL REFERENCES streams(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, PRIMARY KEY(stream_id, user_id));
CREATE TABLE IF NOT EXISTS lessons(
  id INTEGER PRIMARY KEY AUTOINCREMENT, stream_id INTEGER NOT NULL REFERENCES streams(id) ON DELETE CASCADE,
  kind TEXT NOT NULL, title TEXT NOT NULL, descr TEXT NOT NULL DEFAULT '', body TEXT NOT NULL DEFAULT '',
  file TEXT, mime TEXT, size INTEGER DEFAULT 0, created_by INTEGER, created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS comments(
  id INTEGER PRIMARY KEY AUTOINCREMENT, lesson_id INTEGER NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, text TEXT NOT NULL, created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS views(
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  lesson_id INTEGER NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
  max_pos REAL NOT NULL DEFAULT 0, dur REAL NOT NULL DEFAULT 0, watched REAL NOT NULL DEFAULT 0,
  updated_at INTEGER NOT NULL, PRIMARY KEY(user_id, lesson_id));
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS leads(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, contact TEXT NOT NULL, role TEXT NOT NULL DEFAULT '',
  message TEXT NOT NULL DEFAULT '', ip TEXT, created_at INTEGER NOT NULL, done INTEGER NOT NULL DEFAULT 0);
"""


def db():
    c = sqlite3.connect(DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c


def q(sql, a=(), one=False):
    c = db()
    try:
        r = c.execute(sql, a).fetchall()
        return (r[0] if r else None) if one else r
    finally:
        c.close()


def x(sql, a=()):
    c = db()
    try:
        cur = c.execute(sql, a)
        c.commit()
        return cur.lastrowid
    finally:
        c.close()


def now(): return int(time.time())
def fmt(ts): return datetime.fromtimestamp(ts, TZ).strftime("%d.%m.%Y %H:%M") if ts else "—"
def e(v): return html.escape(str(v)) if v not in (None, "") else "—"
def sha(s): return hashlib.sha256(s.encode()).hexdigest()


def hash_pw(p):
    salt = secrets.token_bytes(16)
    h = hashlib.scrypt(p.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return salt.hex() + "$" + h.hex()


def check_pw(p, stored):
    try:
        s, h = stored.split("$")
        c = hashlib.scrypt(p.encode(), salt=bytes.fromhex(s), n=2 ** 14, r=8, p=1, dklen=32)
        return hmac.compare_digest(c.hex(), h)
    except Exception:
        return False


def get_setting(k, d=""):
    r = q("SELECT value FROM settings WHERE key=?", (k,), one=True)
    return r["value"] if r else d


def set_setting(k, v):
    x("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, v))


def init():
    os.makedirs(VID_DIR, exist_ok=True)
    c = db()
    c.executescript(SCHEMA)
    try:
        c.execute("ALTER TABLE users ADD COLUMN block_reason TEXT NOT NULL DEFAULT ''")
    except sqlite3.OperationalError:
        pass
    c.commit()
    c.close()
    if not q("SELECT 1 FROM users WHERE role='owner'", one=True):
        if len(OWNER_PASSWORD) < 8:
            print("OWNER_PASSWORD айнымалысы (кемінде 8 таңба) орнатылмаған: сайт баптау режимінде", flush=True)
            return
        x("INSERT INTO users(login,name,pw_hash,role,accepted_at,created_at) VALUES(?,?,?,?,?,?)",
          (OWNER_LOGIN, "Бас админ", hash_pw(OWNER_PASSWORD), "owner", now(), now()))


init()
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


class Redir(Exception):
    def __init__(self, url, code=303):
        self.url, self.code = url, code


@app.exception_handler(Redir)
async def _redir(request, exc):
    return RedirectResponse(exc.url, exc.code)


def err_page(text, status):
    return HTMLResponse(f"<meta charset=utf-8><body style='font-family:sans-serif;padding:40px'>"
                        f"<h3>{html.escape(str(text))}</h3><a href='/'>Басты бет</a>", status_code=status)


@app.exception_handler(StarletteHTTPException)
async def _http(request, exc):
    return err_page("Бет табылмады" if exc.status_code == 404 and exc.detail == "Not Found" else exc.detail, exc.status_code)


@app.exception_handler(RequestValidationError)
async def _invalid(request, exc):
    return err_page("Сұраныс қате", 400)


OWNER_OK = False
SETUP_PAGE = ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
              "<body style='font-family:system-ui,sans-serif;background:#f4f6fa;color:#0f172a;padding:40px 16px'>"
              "<div style='max-width:560px;margin:auto;background:#fff;border:1px solid #e2e7ef;border-radius:14px;padding:28px'>"
              "<h2 style='margin-top:0'>Сайт баптау режимінде</h2><p>Бас админ әлі жасалмаған. Railway → сервис → <b>Variables</b> бөліміне қосыңыз:</p>"
              "<ul><li><b>OWNER_LOGIN</b> = өз логиніңіз</li><li><b>OWNER_PASSWORD</b> = күрделі пароль (кемінде 8 таңба)</li></ul>"
              "<p>Сақтағаннан кейін Railway сайтты қайта іске қосады (1–2 минут), содан соң осы бетті жаңартып, кіре аласыз.</p></div>")


@app.middleware("http")
async def sec_headers(request: Request, call_next):
    global OWNER_OK
    if not OWNER_OK and not request.url.path.startswith("/tredis") and request.url.path not in ("/health", "/favicon.ico", "/favicon.png", "/favicon-32.png", "/apple-touch-icon.png", "/logo.png", "/logo-mark.png", "/logo-full.webp"):
        OWNER_OK = bool(q("SELECT 1 FROM users WHERE role='owner'", one=True))
        if not OWNER_OK:
            return HTMLResponse(SETUP_PAGE, status_code=503)
    resp = await call_next(request)
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "same-origin"
    return resp


# ============================================================ AUTH
FAILS: dict = {}


def throttled(key):
    L = [t for t in FAILS.get(key, []) if time.time() - t < 900]
    FAILS[key] = L
    return len(L) >= 8


def fail(key):
    FAILS.setdefault(key, []).append(time.time())


def client_ip(r: Request):
    h = r.headers
    return h.get("x-real-ip") or (h.get("x-forwarded-for", "").split(",")[-1].strip()) or (r.client.host if r.client else "")


def _geo_lookup(ip):
    for url, city_k, country_k in ((f"https://ipwho.is/{ip}", "city", "country"),
                                   (f"https://ipapi.co/{ip}/json/", "city", "country_name")):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "learn-site/1.0"})
            with urllib.request.urlopen(req, timeout=5) as f:
                d = json.load(f)
            if d.get(city_k) or d.get(country_k):
                return d.get(city_k) or "", d.get(country_k) or ""
        except Exception:
            continue
    return None


def geo_update(sid, ip):
    if not ip or ip.startswith(("10.", "192.168.", "127.", "172.16.", "::1", "fd", "100.64.")):
        return
    res = _geo_lookup(ip)
    if res:
        x("UPDATE sessions SET city=?, country=? WHERE id=?", (res[0], res[1], sid))


def current(r: Request):
    tok = r.cookies.get("sid")
    if not tok:
        return None
    s = q("SELECT s.*, u.login, u.name, u.role, u.blocked, u.accepted_at FROM sessions s "
          "JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.revoked=0", (sha(tok),), one=True)
    if not s or s["blocked"] or now() - s["last_seen"] > IDLE:
        return None
    ip = client_ip(r)
    if ip != s["ip"]:
        x("UPDATE sessions SET ip=?, city='', country='', last_seen=? WHERE id=?", (ip, now(), s["id"]))
        threading.Thread(target=geo_update, args=(s["id"], ip), daemon=True).start()
    elif now() - s["last_seen"] > 60:
        x("UPDATE sessions SET last_seen=? WHERE id=?", (now(), s["id"]))
    return dict(s)


BLOCK_DEFAULT = "аккаунт қауіпті деп танылды: оған бірнеше адам немесе бірнеше құрылғы кірген болуы мүмкін"


def blocked_msg(reason):
    return (f"Аккаунтыңыз уақытша бұғатталып, тексеріске жіберілді. Себебі: {reason or BLOCK_DEFAULT}. "
            "Толық ақпарат алу үшін админге хабарласыңыз.")


def blocked_reason(r: Request):
    tok = r.cookies.get("sid")
    if not tok:
        return None
    s_ = q("SELECT u.blocked, u.block_reason FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=?", (sha(tok),), one=True)
    return (s_["block_reason"] or BLOCK_DEFAULT) if s_ and s_["blocked"] else None


def need(r: Request, roles=None, csrf=None):
    u = current(r)
    if not u:
        raise Redir("/login?b=1" if blocked_reason(r) else "/login")
    if csrf is not None and not hmac.compare_digest(csrf or "", u["csrf"]):
        raise HTTPException(403, "CSRF қатесі, бетті жаңартып қайта көріңіз")
    if not u["accepted_at"] and r.url.path not in ("/accept", "/logout", "/rules"):
        raise Redir("/accept")
    if roles and u["role"] not in roles:
        raise HTTPException(403, "Рұқсат жоқ")
    return u


STAFF = ("owner", "admin")


def is_staff(u): return u["role"] in STAFF


def can_manage_stream(u, st):
    return bool(st) and (u["role"] == "owner" or (u["role"] == "admin" and st["created_by"] == u["user_id"]))


def can_see_lesson(u, l):
    if is_staff(u):
        return True
    return bool(q("SELECT 1 FROM enroll WHERE stream_id=? AND user_id=?", (l["stream_id"], u["user_id"]), one=True))


def can_edit_user(u, t):
    if not t or t["role"] == "owner":
        return False
    return u["role"] == "owner" or t["role"] == "student"


# ============================================================ UI
CSS = """
:root{--bg:#f4f6fa;--bg2:#ffffff;--panel:#ffffff;--panel2:#eef2f7;--line:#e2e7ef;--text:#0f172a;--mut:#64748b;
--green:#0b9f63;--green-d:rgba(11,159,99,.10);--red:#e0383e;--red-d:rgba(224,56,62,.09);--gold:#b7791f;--gold-d:rgba(214,158,46,.13);--r:14px}
*{box-sizing:border-box}html{color-scheme:light}
body{margin:0;font-family:Inter,system-ui,-apple-system,"Segoe UI",sans-serif;font-size:15px;line-height:1.55;color:var(--text);background:var(--bg);
background-image:radial-gradient(1100px 480px at 90% -12%,rgba(11,159,99,.08),transparent 60%),radial-gradient(800px 420px at -10% 0%,rgba(59,130,246,.06),transparent 60%);background-attachment:fixed;min-height:100vh}
a{color:var(--green);text-decoration:none}a:hover{text-decoration:underline}
nav{position:sticky;top:0;z-index:50;display:flex;flex-wrap:wrap;align-items:center;gap:4px;padding:10px 22px;background:rgba(255,255,255,.88);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);border-bottom:1px solid var(--line);box-shadow:0 1px 2px rgba(15,23,42,.04)}
nav a{white-space:nowrap}
.brand{display:flex;align-items:center;gap:11px;color:var(--text);margin-right:18px}.brand:hover{text-decoration:none}.gfm{flex:0 0 auto;display:block;filter:drop-shadow(0 4px 10px rgba(6,104,67,.25))}
.wm{font-family:Sora,Inter,system-ui,sans-serif;font-weight:700;font-size:15px;letter-spacing:.16em;text-transform:uppercase;color:var(--text);white-space:nowrap}.wm b{font-weight:800;color:var(--green)}
nav a.nl{color:var(--mut);padding:7px 12px;border-radius:9px;font-size:14px;font-weight:500;transition:color .15s,background .15s}
nav a.nl:hover{color:var(--text);background:var(--panel2);text-decoration:none}
nav a.nl.on{color:var(--green);background:var(--green-d);font-weight:600}
nav form{margin-left:auto;padding-left:10px}
.out{background:var(--bg2);color:var(--text);border:1px solid var(--line);padding:7px 14px;font-size:14px;font-weight:600;white-space:nowrap}.out:hover{border-color:var(--red);color:var(--red);filter:none}
.lnk{background:none!important;border:0;color:var(--mut)!important;cursor:pointer;font:inherit;font-size:14px;font-weight:500;padding:7px 12px;border-radius:9px}
.lnk:hover{color:var(--text)!important;background:var(--panel2)!important;filter:none}.lnk.del{color:var(--red)!important;padding:2px 6px;font-size:13px}
main{max-width:1080px;margin:30px auto 70px;padding:0 16px}
h1{font-size:27px;letter-spacing:-.02em;margin:0 0 16px;line-height:1.25}h2{font-size:19px;margin:30px 0 12px;letter-spacing:-.01em}h3{font-size:16px;margin:18px 0 8px}
.card{background:linear-gradient(180deg,var(--panel),var(--bg2));border:1px solid var(--line);border-radius:var(--r);padding:22px;margin-bottom:16px;box-shadow:0 1px 2px rgba(15,23,42,.04),0 8px 24px -16px rgba(15,23,42,.18)}
.card>h3:first-child,.card>h2:first-child{margin-top:0}
.card.danger{border-color:rgba(224,56,62,.35);background:linear-gradient(180deg,rgba(224,56,62,.05),var(--bg2))}
input,select,textarea{width:100%;padding:11px 13px;border:1px solid #d5dce6;border-radius:10px;font:inherit;color:var(--text);background:#fff;margin:6px 0 14px;outline:none;transition:border-color .15s,box-shadow .15s}
input:focus,select:focus,textarea:focus{border-color:var(--green);box-shadow:0 0 0 3px rgba(11,159,99,.15)}
input::placeholder,textarea::placeholder{color:#94a3b8}textarea{min-height:96px;resize:vertical}
input[type=checkbox]{width:17px;height:17px;margin:0 9px 0 0;accent-color:var(--green);vertical-align:-3px;cursor:pointer;flex:0 0 auto}
input[type=file]{padding:9px;cursor:pointer}input[type=file]::file-selector-button{background:var(--panel2);color:var(--text);border:1px solid var(--line);border-radius:8px;padding:7px 12px;margin-right:12px;font:inherit;cursor:pointer}
button,.btn{background:var(--green);color:#fff;border:0;border-radius:10px;padding:10px 18px;font:inherit;font-weight:600;cursor:pointer;text-decoration:none;display:inline-block;transition:filter .15s,transform .05s}
button:hover,.btn:hover{filter:brightness(1.1);text-decoration:none}button:active{transform:translateY(1px)}button:disabled{opacity:.55;cursor:wait}
button.red,.red{background:var(--red);color:#fff}button.gray{background:var(--panel2);color:var(--text);border:1px solid var(--line)}button.green{background:var(--green)}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:center}.row>*{flex:0 0 auto}
.tw{overflow-x:auto;border:1px solid var(--line);border-radius:var(--r);background:var(--panel);margin-bottom:16px}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{text-align:left;padding:12px 14px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--mut);font-weight:600;font-size:11.5px;text-transform:uppercase;letter-spacing:.06em;background:var(--bg2);white-space:nowrap}
tr:last-child td{border-bottom:0}tr:hover td{background:#f8fafc}td a{color:var(--text);font-weight:600}td a:hover{color:var(--green)}
.mut{color:var(--mut);font-size:13px}
.tag{display:inline-block;padding:2px 10px;border-radius:99px;font-size:12px;font-weight:600;background:var(--panel2);color:var(--mut);border:1px solid var(--line);white-space:nowrap}
.tag.r{background:var(--red-d);color:#c22a30;border-color:rgba(224,56,62,.25)}.tag.g{background:var(--green-d);color:#087f50;border-color:rgba(11,159,99,.25)}.tag.y{background:var(--gold-d);color:#92600e;border-color:rgba(214,158,46,.3)}
.err,.ok{padding:12px 15px;border-radius:10px;margin-bottom:16px;border:1px solid}
.err{background:var(--red-d);border-color:rgba(224,56,62,.3);color:#b4232a}.ok{background:var(--green-d);border-color:rgba(11,159,99,.3);color:#076a43}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(165px,1fr));gap:12px;margin-bottom:10px}
.stat{background:linear-gradient(180deg,var(--panel),var(--bg2));border:1px solid var(--line);border-radius:var(--r);padding:16px 18px}
.stat .k{color:var(--mut);font-size:12.5px;font-weight:500}.stat .v{font-size:28px;font-weight:700;letter-spacing:-.02em;margin-top:2px;font-variant-numeric:tabular-nums}
.head{margin-bottom:18px}.head h1{margin:0}
.sc{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:16px}
.sc .card{margin:0}.sc h2{margin:0 0 4px;font-size:18px}.sc h2 a{color:var(--text)}.sc h2 a:hover{color:var(--green);text-decoration:none}
ul.l{list-style:none;padding:0;margin:0}
ul.l li{display:flex;align-items:center;gap:12px;padding:11px 13px;border:1px solid var(--line);border-radius:11px;margin-bottom:8px;background:#fbfcfe;transition:border-color .15s,transform .15s}
ul.l li:hover{border-color:rgba(11,159,99,.5);transform:translateX(2px)}
ul.l a{color:var(--text);font-weight:600;flex:1;min-width:0}ul.l a:hover{text-decoration:none;color:var(--green)}
.ico{flex:0 0 34px;height:34px;border-radius:9px;display:grid;place-items:center;background:var(--green-d);color:var(--green);font-size:13px}.ico.a{background:var(--gold-d);color:var(--gold)}
.bar{flex:0 0 90px;height:6px;border-radius:99px;background:var(--panel2);overflow:hidden}.bar i{display:block;height:100%;background:var(--green);border-radius:99px}
.pct{font-size:12px;color:var(--mut);width:36px;text-align:right;font-variant-numeric:tabular-nums}
.cm{padding:13px 0;border-bottom:1px solid var(--line)}
.av{display:inline-grid;place-items:center;width:28px;height:28px;border-radius:50%;background:var(--panel2);color:var(--green);font-weight:700;font-size:13px;margin-right:8px;vertical-align:middle}
.prose{line-height:1.75}.prose h3{font-size:18px;margin-top:22px}.prose ul{padding-left:20px}.prose li{margin:4px 0}
.picks{max-height:340px;overflow:auto;border:1px solid var(--line);border-radius:10px;background:#fff;margin:10px 0 14px}
.picks label{display:flex;align-items:center;padding:10px 13px;border-bottom:1px solid var(--line);cursor:pointer}.picks label:last-child{border-bottom:0}.picks label:hover{background:var(--panel2)}
.pickall{display:flex;align-items:center;gap:14px;flex-wrap:wrap}.pickall label{display:flex;align-items:center;font-weight:600;cursor:pointer}
.pickall input[type=search]{max-width:260px;margin:0 0 0 auto}
.pw{position:relative;background:#000;border-radius:var(--r);overflow:hidden;border:1px solid var(--line);user-select:none;-webkit-user-select:none;-webkit-touch-callout:none}
.pw video{width:100%;display:block;max-height:75vh}.pw:fullscreen video,.pw.fs video{max-height:100vh;height:100%}
.pw.fs{position:fixed;inset:0;z-index:1000;border-radius:0;display:flex;align-items:center}
#fsx{display:none;position:absolute;top:10px;right:10px;z-index:4;background:rgba(0,0,0,.55);color:#fff}.pw.fs #fsx{display:block}
#wm{position:absolute;pointer-events:none;color:rgba(255,255,255,.38);font-size:15px;text-shadow:0 0 4px #000;z-index:3;transition:all 1.5s}
#wm2{position:absolute;pointer-events:none;color:rgba(255,255,255,.18);font-size:13px;right:10px;bottom:52px;z-index:3}
#shade{display:none;position:absolute;inset:0;background:#000;color:#fff;z-index:5;align-items:center;justify-content:center;text-align:center;padding:20px}
.auth{min-height:100vh;display:grid;place-items:center;padding:24px 16px;position:relative;overflow:hidden}
.auth .bgc{position:absolute;left:0;right:0;bottom:0;width:100%;height:55%;opacity:.7;pointer-events:none}
.login{width:100%;max-width:400px;position:relative;z-index:1;padding:30px}
.login .lg{display:flex;flex-direction:column;align-items:center;gap:14px;margin:0 0 8px}.login .lg .wm{font-size:22px;letter-spacing:.2em}.login .sub{text-align:center;color:var(--mut);margin:0 0 22px;font-size:14px}
.login button{width:100%;padding:12px;margin-top:4px}
.copy{margin-top:18px}
button.sm,.btn.sm{padding:6px 11px;font-size:13px;border-radius:8px}
.bigav{flex:0 0 58px;width:58px;height:58px;border-radius:50%;background:var(--green-d);color:var(--green);display:grid;place-items:center;font-weight:700;font-size:23px;font-family:Sora,Inter,sans-serif}
.uh{display:flex;gap:16px;align-items:center}.uh .chips{margin-top:8px}
.note{background:var(--panel2);border:1px solid var(--line);color:var(--mut);padding:12px 15px;border-radius:10px;margin-bottom:16px}
.acts{display:grid;gap:12px}.act{display:flex;justify-content:space-between;align-items:center;gap:14px;flex-wrap:wrap;padding:14px 16px;border:1px solid var(--line);border-radius:12px;background:#fbfcfe}
.act b{display:block}.act .mut{display:block;max-width:560px}
tr.sx{cursor:pointer}tr.sx .chev{display:inline-block;width:16px;color:var(--mut);transition:transform .15s}tr.sx.open .chev{transform:rotate(90deg)}
tr.sx.open td{background:var(--green-d)}tr.sd>td{background:#f8fafc;padding:4px 14px 16px}tr.sd .tw{margin:8px 0 6px;background:#fff}
.nw{white-space:nowrap}
tr.rl{cursor:pointer}tr.rl:hover td{background:var(--green-d)}tr.rl td a:not(.btn){color:var(--text)}tr.rl:hover td a:not(.btn){color:var(--green)}
.btn.gray{background:var(--panel2);color:var(--text);border:1px solid var(--line)}
.fl{display:block;font-size:13px;font-weight:600;color:var(--text);margin-bottom:2px}
.hint{margin:-8px 0 14px;font-size:12.5px;color:var(--mut)}
.two{display:grid;grid-template-columns:1fr 1fr;gap:0 16px}
.ph{display:flex;align-items:flex-start;justify-content:space-between;gap:14px;flex-wrap:wrap;margin-bottom:20px}.ph h1{margin:0}.ph p{margin:6px 0 0}
.crumb{display:inline-block;font-size:13px;font-weight:500;color:var(--mut);margin-bottom:10px}.crumb:hover{color:var(--green)}
.chips{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}
.chip{display:inline-flex;align-items:center;gap:6px;padding:4px 11px;border-radius:99px;background:var(--bg2);border:1px solid var(--line);font-size:13px;color:var(--mut)}.chip b{color:var(--text)}
.tabs{display:flex;gap:2px;border-bottom:1px solid var(--line);margin:0 0 20px;overflow-x:auto}
.tabs a{padding:10px 15px;color:var(--mut);font-weight:600;font-size:14px;border-bottom:2px solid transparent;margin-bottom:-1px;white-space:nowrap}
.tabs a:hover{color:var(--text);text-decoration:none}.tabs a.on{color:var(--green);border-bottom-color:var(--green)}
.tab{display:none}.tab.on{display:block}.collapse{display:none}.collapse.on{display:block}
.scards{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:14px}
a.scard{display:flex;flex-direction:column;color:var(--text);background:var(--panel);border:1px solid var(--line);border-radius:var(--r);padding:18px 18px 16px;transition:border-color .15s,box-shadow .15s,transform .15s}
a.scard:hover{text-decoration:none;border-color:rgba(11,159,99,.5);box-shadow:0 10px 26px -16px rgba(15,23,42,.28);transform:translateY(-2px)}
.scard .si{width:40px;height:40px;border-radius:11px;display:grid;place-items:center;background:var(--green-d);color:var(--green);font-weight:700;font-size:16px;margin-bottom:12px}
.scard h3{margin:0 0 4px;font-size:17px}.scard p{margin:0 0 14px;color:var(--mut);font-size:14px;flex:1}
.scard .meta{display:flex;gap:14px;flex-wrap:wrap;font-size:13px;color:var(--mut);padding-top:12px;border-top:1px solid var(--line)}
.kinds{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:6px 0 16px}
.kinds label{border:1.5px solid var(--line);border-radius:12px;padding:14px 16px;cursor:pointer;display:flex;gap:12px;align-items:center;background:#fff;transition:border-color .15s,background .15s}
.kinds label:hover{border-color:#b8c2d0}.kinds input{position:absolute;opacity:0;pointer-events:none}
.kinds label.sel{border-color:var(--green);background:var(--green-d)}
.kinds .ki{font-size:24px;line-height:1}.kinds b{display:block;font-size:15px}.kinds small{color:var(--mut);font-size:12.5px}
.empty{text-align:center;padding:34px 16px;color:var(--mut)}.empty b{display:block;color:var(--text);font-size:16px;margin-bottom:4px}
.schips{display:flex;gap:5px;flex-wrap:wrap}.schips .tag{font-weight:500}
.pwrow{display:flex;gap:8px;align-items:center}.pwrow input{flex:1}.pwrow button{margin:6px 0 14px;white-space:nowrap}
@media(max-width:640px){.two,.kinds{grid-template-columns:1fr}main{margin-top:20px}nav .brand .wm{display:none}nav a.nl{padding:6px 9px;font-size:13px}h1{font-size:23px}.card{padding:16px}nav{padding:10px 14px}.bar{flex-basis:56px}.pickall input[type=search]{max-width:none;margin:0}}
/* ---- GENESIS FLOW: black + gold + blue ---- */
:root{--bg:#f7f5f0;--bg2:#fff;--panel:#fff;--panel2:#f2eee5;--line:#e7e1d4;--text:#17140e;--mut:#6f6758;
--green:#a3720d;--green-d:rgba(201,150,46,.13);--gold:#c9962e;--gold-d:rgba(201,150,46,.14);--blue:#1795c9;--blue-d:rgba(26,163,217,.12)}
body{background-image:radial-gradient(1100px 480px at 90% -12%,rgba(201,150,46,.10),transparent 60%),radial-gradient(800px 420px at -10% 0%,rgba(26,163,217,.07),transparent 60%)}
nav{background:rgba(8,8,10,.95);border-bottom:1px solid rgba(201,150,46,.4);box-shadow:0 8px 26px -14px rgba(0,0,0,.6)}
.brand{color:#f3ecdc}nav a.nl{color:#b9b1a1}nav a.nl:hover{color:#fff;background:rgba(255,255,255,.07)}
nav a.nl.on{color:#f0cf7a;background:rgba(201,150,46,.16)}
.out{background:transparent;color:#e9e2d2;border:1px solid rgba(255,255,255,.2);box-shadow:none}.out:hover{border-color:#e0383e;color:#ff8a8f;filter:none}
.gfm{width:46px;height:46px;object-fit:contain;filter:drop-shadow(0 0 10px rgba(201,150,46,.35))}
.wm{font-family:Cinzel,Georgia,serif;font-weight:700;font-size:19px;letter-spacing:.05em;text-transform:none}
.wm .g{background:linear-gradient(180deg,#fbe39a 0%,#d9a93f 55%,#a7741a 100%);-webkit-background-clip:text;background-clip:text;color:transparent}
.wm b{font-weight:700;background:linear-gradient(180deg,#a8ecff 0%,#2bb5e8 60%,#1279a8 100%);-webkit-background-clip:text;background-clip:text;color:transparent}
button,.btn{background:linear-gradient(135deg,#f3d47e 0%,#d3a23a 50%,#a9771a 100%);color:#1b1406;box-shadow:inset 0 1px 0 rgba(255,255,255,.45)}
button.red,.red{background:var(--red);color:#fff;box-shadow:none}button.gray,.btn.gray{background:var(--panel2);color:var(--text);border:1px solid var(--line);box-shadow:none}
button.green{background:#1f9d55;color:#fff;box-shadow:none}
input:focus,select:focus,textarea:focus{border-color:#c9962e;box-shadow:0 0 0 3px rgba(201,150,46,.18)}input[type=checkbox]{accent-color:#b8861f}
.tag.g{background:rgba(11,159,99,.10);color:#087f50;border-color:rgba(11,159,99,.25)}.ok{background:rgba(11,159,99,.10);border-color:rgba(11,159,99,.3);color:#076a43}
.ico{background:var(--gold-d);color:#a3720d}.ico.a{background:var(--blue-d);color:var(--blue)}
.bar i{background:linear-gradient(90deg,#d3a23a,#2bb5e8)}
.scard .si,.bigav{background:linear-gradient(135deg,#f3d47e,#b8861f);color:#1b1406}
a.scard:hover,ul.l li:hover{border-color:rgba(201,150,46,.6)}tr.rl:hover td,tr.sx.open td{background:var(--gold-d)}
.kinds label.sel{border-color:#c9962e;background:var(--gold-d)}
.auth{background:#000;background-image:radial-gradient(700px 420px at 50% 26%,rgba(201,150,46,.22),transparent 70%),radial-gradient(600px 380px at 78% 85%,rgba(26,163,217,.13),transparent 70%)}
.authw{width:100%;max-width:400px;position:relative;z-index:1}
.lgimg{display:block;width:min(320px,76vw);height:auto;margin:0 auto 8px}
.login{background:rgba(18,18,22,.88);border:1px solid rgba(201,150,46,.38);color:#e9e2d2;box-shadow:0 30px 80px -30px rgba(0,0,0,.95)}
.login .sub{color:#a39b8b;margin-bottom:18px}.login input{background:#0c0c0f;border-color:#2b2a30;color:#f3ecdc}.login input:focus{border-color:#c9962e}
.login .err{background:rgba(224,56,62,.12);color:#ff9aa0;border-color:rgba(224,56,62,.4)}
"""

def wordmark():
    head, _, last = SITE_NAME.rpartition(" ")
    if not head:
        return f'<span class="wm"><span class="g">{html.escape(last)}</span></span>'
    return f'<span class="wm"><span class="g">{html.escape(head)}</span> <b>{html.escape(last)}</b></span>'


LOGO = '<img class="gfm" src="/logo-mark.png?v=3" width="46" height="46" alt="">'

NAV_JS = ("<script>(function(){var p=location.pathname;document.querySelectorAll('nav a.nl').forEach(function(a){var h=a.getAttribute('href');"
          "if(p===h||(h!=='/'&&p.indexOf(h)===0)||(h==='/streams'&&p.indexOf('/stream/')===0))a.classList.add('on')})})()</script>")


def cs(u): return f'<input type="hidden" name="csrf" value="{html.escape(u["csrf"])}">'


def page(u, title, body, status=200, bare=False):
    nav = ""
    if u:
        links = [("/", "Сабақтар")]
        if is_staff(u):
            links = [("/streams", "Ағындар"), ("/admin/users", "Қолданушылар"), ("/admin/security", "Қауіпсіздік"),
                     ("/admin/analytics", "Аналитика")]
            if u["role"] == "owner":
                links.append(("/admin/rules", "Ережелер мәтіні"))
                links.append(("/admin/leads", "Заявки"))
        links += [("/rules", "Ережелер"), ("/account", "Профиль")]
        nav = (f'<nav><a class="brand" href="/">{LOGO}{wordmark()}</a>' +
               "".join(f'<a class="nl" href="{a}">{e(t)}</a>' for a, t in links) +
               f'<form method="post" action="/logout">{cs(u)}<button class="out" title="Аккаунттан шығу">Шығу ({e(u["login"])}) ⎋</button></form></nav>{NAV_JS}')
    inner = body if bare else f"<main>{body}</main>"
    return HTMLResponse(f"<!doctype html><html lang=kk><head><meta charset=utf-8>"
                        f"<meta name=viewport content='width=device-width,initial-scale=1'><meta name=theme-color content='#08080a'>"
                        f"<title>{e(title)} · {e(SITE_NAME)}</title>"
                        f"<link rel=preconnect href='https://fonts.googleapis.com'><link rel=preconnect href='https://fonts.gstatic.com' crossorigin>"
                        f"<link href='https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Sora:wght@600;700;800&family=Cinzel:wght@600;700&display=swap' rel=stylesheet>"
                        f"<link rel=icon type=image/png sizes=48x48 href='/favicon.png?v=3'><link rel=icon type=image/png sizes=32x32 href='/favicon-32.png?v=3'>"
                        f"<link rel=apple-touch-icon href='/apple-touch-icon.png?v=3'>"
                        f"<style>{CSS}</style></head><body>{nav}{inner}</body></html>",
                        status_code=status, headers={"Cache-Control": "no-store"})


def render_text(t):
    out, ul = [], False
    for ln in (t or "").splitlines():
        ln = ln.rstrip()
        if ln.startswith("- "):
            if not ul:
                out.append("<ul>")
                ul = True
            out.append(f"<li>{html.escape(ln[2:])}</li>")
            continue
        if ul:
            out.append("</ul>")
            ul = False
        if ln.startswith("## "):
            out.append(f"<h3>{html.escape(ln[3:])}</h3>")
        elif ln:
            out.append(f"<p>{html.escape(ln)}</p>")
    if ul:
        out.append("</ul>")
    return "".join(out)


def ua_name(ua):
    ua = ua or ""
    b = ("Edge" if ("Edg/" in ua or "EdgiOS" in ua) else "Firefox" if ("Firefox/" in ua or "FxiOS" in ua) else
         "Chrome" if ("Chrome/" in ua or "CriOS" in ua) else "Safari" if "Safari/" in ua else "Браузер")
    o = ("iPhone/iPad" if ("iPhone" in ua or "iPad" in ua) else "Android" if "Android" in ua else
         "Windows" if "Windows" in ua else "macOS" if "Mac OS X" in ua else "Linux" if "Linux" in ua else "?")
    return f"{b} · {o}"


def msg_from(r: Request):
    m, kind = r.query_params.get("m"), r.query_params.get("k", "ok")
    return f'<div class="{"err" if kind == "e" else "ok"}">{html.escape(m)}</div>' if m else ""


def back(url, m=None, bad=False):
    url, _, frag = url.partition("#")
    if m:
        url += ("&" if "?" in url else "?") + f"m={quote(m)}" + ("&k=e" if bad else "")
    return RedirectResponse(url + ("#" + frag if frag else ""), 303)


TOGGLE_JS = "<script>function tg(i){var el=document.getElementById(i);el.classList.toggle('on');if(el.classList.contains('on')){var f=el.querySelector('input:not([type=hidden])');if(f)f.focus()}}</script>"
TABS_JS = ("<script>(function(){function go(){var h=(location.hash||'').slice(1),t=[].slice.call(document.querySelectorAll('.tab'));"
           "if(!t.some(function(x){return x.id==='t-'+h}))h=t.length?t[0].id.slice(2):'';"
           "t.forEach(function(x){x.classList.toggle('on',x.id==='t-'+h)});"
           "document.querySelectorAll('.tabs a').forEach(function(a){a.classList.toggle('on',a.getAttribute('href')==='#'+h)})}"
           "window.addEventListener('hashchange',go);go()})()</script>")


def my_streams(u):
    if u["role"] == "owner":
        return q("SELECT * FROM streams ORDER BY id DESC")
    return q("SELECT * FROM streams WHERE created_by=? ORDER BY id DESC", (u["user_id"],))


def stream_picks(streams, checked=(), name="streams"):
    if not streams:
        return '<p class="mut">Әзірге ағын жоқ. Алдымен «Ағындар» бетінде ағын ашыңыз.</p>'
    return '<div class="picks">' + "".join(
        f'<label><input type="checkbox" name="{name}" value="{st["id"]}" {"checked" if st["id"] in checked else ""}>{e(st["title"])}</label>'
        for st in streams) + "</div>"


def table(head, rows_html):
    return '<div class="tw"><table><tr>' + "".join(f"<th>{h}</th>" for h in head) + "</tr>" + rows_html + "</table></div>"


# ============================================================ LOGIN / ACCOUNT
CHART_BG = ('<svg class="bgc" viewBox="0 0 1200 400" preserveAspectRatio="none" aria-hidden="true">'
            '<defs><linearGradient id="gf" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#16c784" stop-opacity=".22"/>'
            '<stop offset="1" stop-color="#16c784" stop-opacity="0"/></linearGradient></defs>'
            '<path d="M0 330 L80 300 L150 315 L230 260 L300 280 L380 220 L450 240 L520 190 L600 210 L680 150 L760 175 L840 120 '
            'L920 140 L1000 90 L1080 105 L1200 50 L1200 400 L0 400Z" fill="url(#gf)"/>'
            '<path d="M0 330 L80 300 L150 315 L230 260 L300 280 L380 220 L450 240 L520 190 L600 210 L680 150 L760 175 L840 120 '
            'L920 140 L1000 90 L1080 105 L1200 50" fill="none" stroke="#16c784" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>')


def login_page(err="", status=200):
    body = (f'<div class="auth"><div class="authw"><img class="lgimg" src="/logo-full.webp" alt="{e(SITE_NAME)}"><div class="card login">'
            f'<p class="sub">Трейдингті жүйелі үйренетін жабық платформа. Аккаунтты админ береді.</p>'
            + (f'<div class="err">{html.escape(err)}</div>' if err else "") +
            '<form method="post" action="/login">Логин<input name="login" autocomplete="username" autocapitalize="none" required autofocus>'
            'Пароль<input name="password" type="password" autocomplete="current-password" required>'
            '<button>Кіру</button></form></div>'
            '<p style="text-align:center;margin-top:18px"><a href="/tredis/kz" style="color:#9aa3b2">← TREDIS басты беті</a></p></div></div>')
    return page(None, "Кіру", body, status, bare=True)


@app.get("/login")
def login_get(r: Request):
    if current(r):
        raise Redir("/")
    if r.query_params.get("b"):
        reason = blocked_reason(r)
        if reason:
            return login_page(blocked_msg(reason), 403)
    return login_page()


@app.post("/login")
def login_post(r: Request, login: str = Form(""), password: str = Form("")):
    ip, lg = client_ip(r), login.strip().lower()
    k1, k2 = "ip:" + ip, "u:" + lg
    if throttled(k1) or throttled(k2):
        return login_page("Тым көп талпыныс. 15 минуттан кейін қайталаңыз.", 429)
    u = q("SELECT * FROM users WHERE login=?", (lg,), one=True)
    if not u or not check_pw(password, u["pw_hash"]):
        fail(k1)
        fail(k2)
        return login_page("Логин немесе пароль қате.", 401)
    if u["blocked"]:
        return login_page(blocked_msg(u["block_reason"]), 403)
    did = r.cookies.get("did") or secrets.token_hex(16)
    if u["lock_device"] and q("SELECT 1 FROM sessions WHERE user_id=? AND forgot=0 AND device_id!=? LIMIT 1",
                              (u["id"], did), one=True):
        return login_page("Аккаунт басқа құрылғыға байланған. Админге хабарласыңыз.", 403)
    tok, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(16)
    sid = x("INSERT INTO sessions(user_id,token,csrf,device_id,ua,ip,created_at,last_seen) VALUES(?,?,?,?,?,?,?,?)",
            (u["id"], sha(tok), csrf, did, r.headers.get("user-agent", "")[:300], ip, now(), now()))
    threading.Thread(target=geo_update, args=(sid, ip), daemon=True).start()
    resp = RedirectResponse("/", 303)
    sec = r.headers.get("x-forwarded-proto") == "https" or r.url.scheme == "https"
    resp.set_cookie("sid", tok, httponly=True, secure=sec, samesite="lax", max_age=IDLE)
    resp.set_cookie("did", did, httponly=True, secure=sec, samesite="lax", max_age=2 * 365 * 86400)
    return resp


@app.post("/logout")
def logout(r: Request, csrf: str = Form("")):
    u = current(r)
    if u and hmac.compare_digest(csrf or "", u["csrf"]):
        x("UPDATE sessions SET revoked=1 WHERE id=?", (u["id"],))
    resp = RedirectResponse("/tredis/kz", 303)
    resp.delete_cookie("sid")
    return resp


@app.get("/rules")
def rules(r: Request):
    u = current(r)
    if not u:
        raise Redir("/login")
    return page(u, "Ережелер", f'<div class="card"><h1>Көру ережелері, қауіпсіздік және авторлық құқық</h1>'
                               f'{render_text(get_setting("rules", DEFAULT_RULES))}</div>')


@app.get("/accept")
def accept_get(r: Request):
    u = current(r)
    if not u:
        raise Redir("/login")
    if u["accepted_at"]:
        raise Redir("/")
    return page(u, "Ережелермен келісу",
                f'<div class="card"><h1>Ережелермен келісу</h1>{render_text(get_setting("rules", DEFAULT_RULES))}'
                f'<form method="post" action="/accept">{cs(u)}<label><input type="checkbox" name="ok" value="1" required>'
                f'Ережелермен таныстым және келісемін</label><br><br><button>Жалғастыру</button></form></div>')


@app.post("/accept")
def accept_post(r: Request, csrf: str = Form(""), ok: str = Form("")):
    u = need(r, csrf=csrf)
    if ok:
        x("UPDATE users SET accepted_at=? WHERE id=?", (now(), u["user_id"]))
    return back("/")


@app.get("/account")
def account(r: Request):
    u = need(r)
    return page(u, "Профиль", msg_from(r) + f'<div class="card"><h1>Профиль</h1><p>{e(u["name"])} · <b>{e(u["login"])}</b></p>'
                f'<h3>Парольді өзгерту</h3><form method="post" action="/account">{cs(u)}Ескі пароль'
                f'<input type="password" name="old" required>Жаңа пароль (кемінде 8 таңба)<input type="password" name="new" minlength="8" required>'
                f'<button>Сақтау</button></form></div>')


@app.post("/account")
def account_post(r: Request, csrf: str = Form(""), old: str = Form(""), new: str = Form("")):
    u = need(r, csrf=csrf)
    row = q("SELECT pw_hash FROM users WHERE id=?", (u["user_id"],), one=True)
    if not check_pw(old, row["pw_hash"]):
        return back("/account", "Ескі пароль қате", True)
    if len(new) < 8:
        return back("/account", "Пароль тым қысқа", True)
    x("UPDATE users SET pw_hash=? WHERE id=?", (hash_pw(new), u["user_id"]))
    x("UPDATE sessions SET revoked=1 WHERE user_id=? AND id!=?", (u["user_id"], u["id"]))
    return back("/account", "Пароль өзгертілді, басқа құрылғылардағы сессиялар жабылды")


# ============================================================ STUDENT: HOME / STREAMS / LESSONS
def progress(uid, lid):
    v = q("SELECT max_pos,dur FROM views WHERE user_id=? AND lesson_id=?", (uid, lid), one=True)
    if not v:
        return None
    return min(100, int(v["max_pos"] / v["dur"] * 100)) if v["dur"] > 0 else -1


def lesson_list(u, sid):
    rows = q("SELECT * FROM lessons WHERE stream_id=? ORDER BY id", (sid,))
    if not rows:
        return '<p class="mut">Әзірге сабақ жоқ.</p>'
    out = '<ul class="l">'
    for n, l in enumerate(rows, 1):
        pr = progress(u["user_id"], l["id"])
        if is_staff(u):
            ico = '<span class="ico">▶</span>' if l["kind"] == "video" else '<span class="ico a">≡</span>'
            kind = "видео" if l["kind"] == "video" else "мақала"
            out += (f'<li>{ico}<a href="/lesson/{l["id"]}"><span class="mut">{n}.</span> {e(l["title"])}</a>'
                    f'<span class="tag">{kind}</span><span class="mut">{fmt(l["created_at"])[:10]}</span></li>')
            continue
        if l["kind"] == "video":
            pct = 0 if pr is None or pr < 0 else pr
            tail = f'<span class="bar"><i style="width:{pct}%"></i></span><span class="pct">{pct}%</span>'
            ico = '<span class="ico">▶</span>'
        else:
            tail = '<span class="tag g">оқылды</span>' if pr is not None else '<span class="tag">мақала</span>'
            ico = '<span class="ico a">≡</span>'
        out += f'<li>{ico}<a href="/lesson/{l["id"]}"><span class="mut">{n}.</span> {e(l["title"])}</a>{tail}</li>'
    return out + "</ul>"


@app.get("/")
def index(r: Request):
    u = need(r)
    if is_staff(u):
        raise Redir("/streams")
    rows = q("SELECT s.* FROM streams s JOIN enroll e ON e.stream_id=s.id WHERE e.user_id=? ORDER BY s.id DESC", (u["user_id"],))
    body = (f'<div class="head"><h1>Менің сабақтарым</h1><p class="mut" style="margin:6px 0 0">'
            f'Сәлем, {e(u["name"] or u["login"])}! Оқуды жалғастырыңыз.</p></div>')
    if not rows:
        body += '<div class="card">Сізге әлі ағын ашылмаған. Админге хабарласыңыз.</div>'
    body += '<div class="sc">' + "".join(
        f'<div class="card"><h2><a href="/stream/{s["id"]}">{e(s["title"])}</a></h2>'
        f'<p class="mut" style="margin:0 0 14px">{e(s["descr"])}</p>{lesson_list(u, s["id"])}</div>' for s in rows) + "</div>"
    return page(u, "Сабақтар", body)


@app.get("/streams")
def streams(r: Request):
    u = need(r, STAFF)
    rows = q("SELECT s.*, (SELECT COUNT(*) FROM lessons l WHERE l.stream_id=s.id) lc, "
             "(SELECT COUNT(*) FROM enroll e WHERE e.stream_id=s.id) ec, u.login author FROM streams s "
             "LEFT JOIN users u ON u.id=s.created_by "
             + ("" if u["role"] == "owner" else "WHERE s.created_by=? ") + "ORDER BY s.id DESC",
             () if u["role"] == "owner" else (u["user_id"],))
    body = msg_from(r) + ('<div class="ph"><div><h1>Ағындар</h1><p class="mut">Ағын ашыңыз, ішіне сабақ қосып, студенттерді тіркеңіз.</p></div>'
                          '<button type="button" onclick="tg(\'nw\')">+ Жаңа ағын</button></div>')
    body += (f'<div class="card collapse{" on" if not rows else ""}" id="nw"><h3>Жаңа ағын</h3><form method="post" action="/streams">{cs(u)}'
             f'<label class="fl">Атауы</label><input name="title" required placeholder="Мысалы: Қазан 2026 ағыны">'
             f'<label class="fl">Сипаттамасы</label><textarea name="descr" placeholder="Міндетті емес"></textarea>'
             f'<div class="row"><button>Ағын ашу</button><button type="button" class="gray" onclick="tg(\'nw\')">Болдырмау</button></div></form></div>')
    if rows:
        body += '<div class="scards">' + "".join(
            f'<a class="scard" href="/stream/{s["id"]}"><span class="si">{html.escape(s["title"][:1].upper())}</span>'
            f'<h3>{e(s["title"])}</h3><p>{html.escape(s["descr"] or "")}</p>'
            f'<div class="meta"><span>🎬 {s["lc"]} сабақ</span><span>👥 {s["ec"]} студент</span>'
            + (f'<span>✍ {e(s["author"])}</span>' if u["role"] == "owner" else "") + '</div></a>' for s in rows) + "</div>"
    else:
        body += '<div class="card empty"><b>Әзірге ағын жоқ</b>Жоғарыдағы формамен алғашқы ағынды ашыңыз.</div>'
    return page(u, "Ағындар", body + TOGGLE_JS)


@app.post("/streams")
def streams_post(r: Request, csrf: str = Form(""), title: str = Form(""), descr: str = Form("")):
    u = need(r, STAFF, csrf)
    if not title.strip():
        return back("/streams", "Атауын жазыңыз", True)
    sid = x("INSERT INTO streams(title,descr,created_by,created_at) VALUES(?,?,?,?)",
            (title.strip()[:200], descr.strip()[:2000], u["user_id"], now()))
    return back(f"/stream/{sid}#add", "Ағын ашылды. Енді сабақ қосыңыз.")


def get_stream(sid):
    st = q("SELECT * FROM streams WHERE id=?", (sid,), one=True)
    if not st:
        raise HTTPException(404, "Ағын табылмады")
    return st


PICK_JS = """<script>(function(){var all=document.getElementById('pkall'),q=document.getElementById('pkq'),n=document.getElementById('pkn');
function boxes(){return [].slice.call(document.querySelectorAll('.pk'))}
function vis(){return boxes().filter(function(x){return x.parentNode.style.display!=='none'})}
function upd(){var b=boxes(),c=b.filter(function(x){return x.checked}).length,v=vis();n.textContent='Таңдалды: '+c+' / '+b.length;
all.checked=v.length>0&&v.every(function(x){return x.checked});all.indeterminate=!all.checked&&v.some(function(x){return x.checked})}
all.onchange=function(){vis().forEach(function(x){x.checked=all.checked});upd()};
q.oninput=function(){var t=q.value.toLowerCase().trim();boxes().forEach(function(x){var l=x.parentNode;l.style.display=!t||l.dataset.q.indexOf(t)>=0?'':'none'});upd()};
boxes().forEach(function(x){x.onchange=upd});upd()})()</script>"""


@app.get("/stream/{sid}")
def stream_view(sid: int, r: Request):
    u = need(r)
    st = get_stream(sid)
    mg = can_manage_stream(u, st)
    if not is_staff(u) and not q("SELECT 1 FROM enroll WHERE stream_id=? AND user_id=?", (sid, u["user_id"]), one=True):
        raise HTTPException(403, "Бұл ағынға рұқсатыңыз жоқ")
    nl = q("SELECT COUNT(*) c FROM lessons WHERE stream_id=?", (sid,), one=True)["c"]
    ns = q("SELECT COUNT(*) c FROM enroll WHERE stream_id=?", (sid,), one=True)["c"]
    crumb = '<a class="crumb" href="/streams">← Ағындар</a>' if is_staff(u) else '<a class="crumb" href="/">← Менің сабақтарым</a>'
    head = (msg_from(r) + crumb + f'<div class="ph"><div><h1>{e(st["title"])}</h1>'
            + (f'<p class="mut">{html.escape(st["descr"])}</p>' if st["descr"] else "")
            + (f'<div class="chips"><span class="chip">🎬 <b>{nl}</b> сабақ</span><span class="chip">👥 <b>{ns}</b> студент</span></div>' if is_staff(u) else "")
            + "</div></div>")
    if not mg:
        return page(u, st["title"], head + f'<div class="card">{lesson_list(u, sid)}</div>')

    lessons_html = lesson_list(u, sid) if nl else (
        '<div class="empty"><b>Әзірге сабақ жоқ</b>Видеосабақ немесе мақала қосыңыз.<br><br>'
        '<a class="btn" href="#add">+ Сабақ қосу</a></div>')
    studs = q("SELECT id,login,name FROM users WHERE role='student' ORDER BY name")
    enr = {row["user_id"] for row in q("SELECT user_id FROM enroll WHERE stream_id=?", (sid,))}
    checks = "".join(
        f'<label data-q="{html.escape((s["name"] + " " + s["login"]).lower())}"><input type="checkbox" class="pk" name="ids" '
        f'value="{s["id"]}" {"checked" if s["id"] in enr else ""}>{e(s["name"])}&nbsp;<span class="mut">({e(s["login"])})</span></label>'
        for s in studs)
    if studs:
        enroll_html = (f'<div class="card"><h3>Ағын студенттері</h3><p class="mut" style="margin-top:0">Белгіленген студенттер ғана осы ағынның сабақтарын көреді.</p>'
                       f'<form method="post" action="/stream/{sid}/enroll">{cs(u)}'
                       f'<div class="pickall"><label><input type="checkbox" id="pkall">Барлығын таңдау</label>'
                       f'<span class="mut" id="pkn"></span><input type="search" id="pkq" placeholder="Іздеу: аты немесе логин"></div>'
                       f'<div class="picks">{checks}</div><div class="row"><button>Сақтау</button>'
                       f'<a href="/admin/users?stream={sid}" class="mut">+ Осы ағынға жаңа студент ашу</a></div></form></div>' + PICK_JS)
    else:
        enroll_html = (f'<div class="card empty"><b>Студент жоқ</b>Алдымен <a href="/admin/users?stream={sid}">аккаунт ашыңыз</a>.</div>')

    body = head + (f'<div class="tabs"><a href="#lessons">Сабақтар ({nl})</a><a href="#add">+ Сабақ қосу</a>'
                   f'<a href="#students">Студенттер ({ns})</a><a href="#settings">Баптаулар</a></div>')
    body += f'<div class="tab" id="t-lessons"><div class="card">{lessons_html}</div></div>'
    body += f'''<div class="tab" id="t-add"><div class="card"><h3>Жаңа сабақ</h3>
<form method="post" action="/stream/{sid}/lesson" enctype="multipart/form-data" id="upf">{cs(u)}
<span class="fl">Сабақ түрі</span>
<div class="kinds"><label class="sel"><input type="radio" name="kind" value="video" checked><span class="ki">🎬</span><span><b>Видеосабақ</b><small>Видео файл жүктейсіз</small></span></label>
<label><input type="radio" name="kind" value="article"><span class="ki">📄</span><span><b>Мақала</b><small>Мәтін жазасыз</small></span></label></div>
<label class="fl">Атауы</label><input name="title" required placeholder="Мысалы: 1-сабақ. Нарық құрылымы">
<label class="fl">Мазмұндамасы</label><textarea name="descr" placeholder="Сабақта не туралы айтылады (міндетті емес)"></textarea>
<div id="fv"><label class="fl">Видео файл</label><input type="file" name="file" accept="video/*"><p class="hint">mp4, webm, m4v, mov · ең көбі {MAX_MB} МБ</p></div>
<div id="fa" style="display:none"><label class="fl">Мақала мәтіні</label><textarea name="body" style="min-height:220px" placeholder="## Тақырып&#10;Мәтін...&#10;- тізім элементі"></textarea></div>
<div class="row"><button id="upb">Жариялау</button><span id="upp" class="mut"></span></div></form></div></div>
<script>
(function(){{var f=document.getElementById('upf'),fv=document.getElementById('fv'),fa=document.getElementById('fa');
f.querySelectorAll('input[name=kind]').forEach(function(x){{x.addEventListener('change',function(){{
  var a=f.elements.kind.value=='article';fv.style.display=a?'none':'block';fa.style.display=a?'block':'none';
  f.querySelectorAll('.kinds label').forEach(function(l){{l.classList.toggle('sel',l.querySelector('input').checked)}})}})}});
f.addEventListener('submit',function(ev){{
  var fi=f.querySelector('input[type=file]');if(f.elements.kind.value!='video'||!fi.files.length)return;
  ev.preventDefault();var b=document.getElementById('upb'),p=document.getElementById('upp');b.disabled=true;
  var xh=new XMLHttpRequest();xh.open('POST',f.action);
  xh.upload.onprogress=function(e){{if(e.lengthComputable)p.textContent='Жүктелуде: '+Math.round(e.loaded/e.total*100)+'%'}};
  xh.onload=function(){{location.href=xh.responseURL||location.href}};
  xh.onerror=function(){{b.disabled=false;p.textContent='Желі қатесі, қайталап көріңіз'}};
  xh.send(new FormData(f));}});}})();
</script>
<div class="tab" id="t-students">{enroll_html}</div>
<div class="tab" id="t-settings"><div class="card"><h3>Ағын туралы</h3><form method="post" action="/stream/{sid}/edit">{cs(u)}
<label class="fl">Атауы</label><input name="title" value="{html.escape(st["title"])}" required>
<label class="fl">Сипаттамасы</label><textarea name="descr">{html.escape(st["descr"])}</textarea><button>Сақтау</button></form></div>
<div class="card danger"><h3>Ағынды өшіру</h3><p class="mut" style="margin-top:0">Ағын және оның барлық сабағы, видеолары мен пікірлері біржола өшіріледі. Растау үшін өшіру кодын жазыңыз.</p>
<form method="post" action="/stream/{sid}/delete" class="row" onsubmit="return confirm('Ағын біржола өшіріледі. Жалғастырасыз ба?')">{cs(u)}
<input name="code" type="password" inputmode="numeric" autocomplete="off" placeholder="Өшіру коды" required style="max-width:200px;margin:0">
<button class="red">Ағынды өшіру</button></form></div></div>'''
    return page(u, st["title"], body + TABS_JS)


@app.post("/stream/{sid}/edit")
def stream_edit(sid: int, r: Request, csrf: str = Form(""), title: str = Form(""), descr: str = Form("")):
    u = need(r, STAFF, csrf)
    if not can_manage_stream(u, get_stream(sid)):
        raise HTTPException(403, "Рұқсат жоқ")
    if not title.strip():
        return back(f"/stream/{sid}#settings", "Атауын жазыңыз", True)
    x("UPDATE streams SET title=?, descr=? WHERE id=?", (title.strip()[:200], descr.strip()[:2000], sid))
    return back(f"/stream/{sid}#settings", "Сақталды")


@app.post("/stream/{sid}/enroll")
def stream_enroll(sid: int, r: Request, csrf: str = Form(""), ids: list[int] = Form(default=[])):
    u = need(r, STAFF, csrf)
    if not can_manage_stream(u, get_stream(sid)):
        raise HTTPException(403, "Рұқсат жоқ")
    c = db()
    try:
        c.execute("DELETE FROM enroll WHERE stream_id=?", (sid,))
        for i in set(ids):
            if c.execute("SELECT 1 FROM users WHERE id=? AND role='student'", (i,)).fetchone():
                c.execute("INSERT OR IGNORE INTO enroll(stream_id,user_id) VALUES(?,?)", (sid, i))
        c.commit()
    finally:
        c.close()
    return back(f"/stream/{sid}#students", "Студенттер сақталды")


def remove_file(name):
    if name:
        try:
            os.remove(os.path.join(VID_DIR, os.path.basename(name)))
        except OSError:
            pass


@app.post("/stream/{sid}/delete")
def stream_delete(sid: int, r: Request, csrf: str = Form(""), code: str = Form("")):
    u = need(r, STAFF, csrf)
    if not can_manage_stream(u, get_stream(sid)):
        raise HTTPException(403, "Рұқсат жоқ")
    if not DELETE_CODE or not hmac.compare_digest(code.strip().encode(), DELETE_CODE.encode()):
        return back(f"/stream/{sid}#settings", "Өшіру коды қате. Ағын өшірілген жоқ.", True)
    for l in q("SELECT file FROM lessons WHERE stream_id=?", (sid,)):
        remove_file(l["file"])
    x("DELETE FROM streams WHERE id=?", (sid,))
    return back("/streams", "Ағын өшірілді")


@app.post("/stream/{sid}/lesson")
async def lesson_add(sid: int, r: Request, csrf: str = Form(""), kind: str = Form("video"), title: str = Form(""),
                     descr: str = Form(""), body: str = Form(""), file: UploadFile | None = File(None)):
    u = need(r, STAFF, csrf)
    if not can_manage_stream(u, get_stream(sid)):
        raise HTTPException(403, "Рұқсат жоқ")
    if not title.strip():
        return back(f"/stream/{sid}#add", "Атауын жазыңыз", True)
    fname = mime = None
    size = 0
    if kind == "video":
        ext = os.path.splitext(file.filename or "")[1].lower() if file else ""
        if ext not in VIDEO_EXT:
            return back(f"/stream/{sid}#add", "Видео файл (mp4, webm, m4v, mov) таңдаңыз", True)
        fname, mime = secrets.token_hex(16) + ext, VIDEO_EXT[ext]
        path = os.path.join(VID_DIR, fname)
        try:
            with open(path, "wb") as f:
                while True:
                    chunk = await file.read(1 << 20)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > MAX_MB * 1024 * 1024:
                        raise ValueError("big")
                    f.write(chunk)
        except Exception:
            remove_file(fname)
            return back(f"/stream/{sid}", f"Файл жүктелмеді (ең көбі {MAX_MB} МБ)", True)
        if size == 0:
            remove_file(fname)
            return back(f"/stream/{sid}", "Файл бос", True)
    else:
        kind = "article"
        if not body.strip():
            return back(f"/stream/{sid}#add", "Мақала мәтінін жазыңыз", True)
    x("INSERT INTO lessons(stream_id,kind,title,descr,body,file,mime,size,created_by,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
      (sid, kind, title.strip()[:200], descr.strip()[:5000], body[:100000], fname, mime, size, u["user_id"], now()))
    return back(f"/stream/{sid}", "Сабақ жарияланды")


def get_lesson(lid):
    l = q("SELECT l.*, s.title st_title, s.created_by st_owner FROM lessons l JOIN streams s ON s.id=l.stream_id WHERE l.id=?",
          (lid,), one=True)
    if not l:
        raise HTTPException(404, "Сабақ табылмады")
    return l


PLAYER_JS = """<script>
(function(){
var v=document.getElementById('v'),pw=document.getElementById('pw'),wm=document.getElementById('wm'),wm2=document.getElementById('wm2'),shade=document.getElementById('shade');
var tag=__TAG__;
function stamp(){var d=new Date();return tag+' · '+d.toLocaleDateString('ru-RU')+' '+d.toLocaleTimeString('ru-RU',{hour:'2-digit',minute:'2-digit'})}
function mv(){wm.textContent=stamp();wm2.textContent=stamp();wm.style.top=(6+Math.random()*78)+'%';wm.style.left=(4+Math.random()*55)+'%'}
mv();setInterval(mv,7000);
['contextmenu','dragstart'].forEach(function(n){pw.addEventListener(n,function(e){e.preventDefault()})});
v.addEventListener('loadedmetadata',function(){var s=__START__;if(s>5&&s<v.duration-5)v.currentTime=s});
document.addEventListener('visibilitychange',function(){if(document.hidden&&!v.paused)v.pause()});
function hide(){shade.style.display='flex';v.pause();setTimeout(function(){shade.style.display='none'},2500)}
document.addEventListener('keyup',function(e){if(e.key==='PrintScreen'){hide();try{navigator.clipboard.writeText('')}catch(_){}}});
document.addEventListener('keydown',function(e){var k=(e.key||'').toLowerCase();
  if((e.ctrlKey||e.metaKey)&&(k==='s'||k==='p'||k==='u'))e.preventDefault();
  if(e.metaKey&&e.shiftKey&&(k==='3'||k==='4'||k==='5'))hide();});
document.getElementById('fsb').onclick=function(){
  var rq=pw.requestFullscreen||pw.webkitRequestFullscreen;
  if(rq){try{var p=rq.call(pw);if(p&&p.catch)p.catch(function(){pw.classList.add('fs')})}catch(_){pw.classList.add('fs')}}
  else pw.classList.add('fs');
};
document.getElementById('fsx').onclick=function(){pw.classList.remove('fs')};
setInterval(function(){if(!v.paused&&!v.ended){fetch('/api/hb',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF':'__CSRF__'},body:JSON.stringify({l:__LID__,pos:v.currentTime,dur:v.duration||0})}).catch(function(){})}},15000);
})();
</script>"""


@app.get("/lesson/{lid}")
def lesson_view(lid: int, r: Request):
    u = need(r)
    l = get_lesson(lid)
    if not can_see_lesson(u, l):
        raise HTTPException(403, "Бұл сабаққа рұқсатыңыз жоқ")
    x("INSERT OR IGNORE INTO views(user_id,lesson_id,updated_at) VALUES(?,?,?)", (u["user_id"], lid, now()))
    v = q("SELECT max_pos FROM views WHERE user_id=? AND lesson_id=?", (u["user_id"], lid), one=True)
    mg = u["role"] == "owner" or (u["role"] == "admin" and l["st_owner"] == u["user_id"])
    body = msg_from(r) + f'<p><a href="/stream/{l["stream_id"]}">← {e(l["st_title"])}</a></p><h1>{e(l["title"])}</h1>'
    if l["kind"] == "video":
        body += ('<div class="pw" id="pw"><video id="v" src="/media/%d" controls controlsList="nodownload nofullscreen noremoteplayback" '
                 'disablePictureInPicture disableRemotePlayback playsinline webkit-playsinline preload="metadata"></video>'
                 '<div id="wm"></div><div id="wm2"></div><div id="shade">Скриншот пен экран жазуға тыйым салынған</div>'
                 '<button id="fsx" type="button">✕</button></div>'
                 '<p><button class="gray" id="fsb" type="button">⛶ Толық экран</button></p>') % lid
        body += (PLAYER_JS.replace("__TAG__", json.dumps(u["login"])).replace("__START__", str(int(v["max_pos"] if v else 0)))
                 .replace("__CSRF__", u["csrf"]).replace("__LID__", str(lid)))
        if l["descr"]:
            body += f'<div class="card prose">{render_text(l["descr"])}</div>'
        body += '<p class="mut copy">© Материал авторлық құқықпен қорғалған. Жазып алуға, көшіруге және таратуға тыйым салынады. <a href="/rules">Ережелер</a></p>'
    else:
        if l["descr"]:
            body += f'<p class="mut">{e(l["descr"])}</p>'
        body += (f'<div class="card prose" style="user-select:none;-webkit-user-select:none" oncopy="return false">{render_text(l["body"])}</div>'
                 f'<p class="mut copy">© Материал авторлық құқықпен қорғалған. Таратуға тыйым салынады. <a href="/rules">Ережелер</a></p>')
    cms = q("SELECT c.*, u.name, u.login, u.role FROM comments c JOIN users u ON u.id=c.user_id WHERE c.lesson_id=? ORDER BY c.id", (lid,))
    body += f'<h2>Пікірлер ({len(cms)})</h2><div class="card">'
    for c in cms:
        del_btn = ""
        if mg or c["user_id"] == u["user_id"]:
            del_btn = (f'<form method="post" action="/comment/{c["id"]}/delete" style="display:inline">{cs(u)}'
                       f'<button class="lnk del">өшіру</button></form>')
        role = ' <span class="tag y">админ</span>' if c["role"] in STAFF else ""
        body += (f'<div class="cm"><span class="av">{html.escape((c["name"] or c["login"])[:1].upper())}</span>'
                 f'<b>{e(c["name"] or c["login"])}</b>{role} <span class="mut">{fmt(c["created_at"])}</span> {del_btn}'
                 f'<div>{html.escape(c["text"]).replace(chr(10), "<br>")}</div></div>')
    body += (f'<form method="post" action="/lesson/{lid}/comment">{cs(u)}<textarea name="text" maxlength="2000" placeholder="Пікіріңізді жазыңыз" required></textarea>'
             f'<button>Жіберу</button></form></div>')
    if mg:
        body += (f'<div class="card"><h3>Сабақты өзгерту</h3><form method="post" action="/lesson/{lid}/edit">{cs(u)}'
                 f'Атауы<input name="title" value="{html.escape(l["title"])}" required>Мазмұндамасы<textarea name="descr">{html.escape(l["descr"])}</textarea>'
                 + (f'Мақала мәтіні<textarea name="body" style="min-height:200px">{html.escape(l["body"])}</textarea>' if l["kind"] == "article" else "")
                 + f'<button>Сақтау</button></form><br>'
                 f'<form method="post" action="/lesson/{lid}/delete" onsubmit="return confirm(\'Сабақ өшіріледі. Жалғастырасыз ба?\')">{cs(u)}'
                 f'<button class="red">Сабақты өшіру</button></form></div>')
    return page(u, l["title"], body)


@app.post("/lesson/{lid}/comment")
def comment_add(lid: int, r: Request, csrf: str = Form(""), text: str = Form("")):
    u = need(r, csrf=csrf)
    l = get_lesson(lid)
    if not can_see_lesson(u, l):
        raise HTTPException(403, "Рұқсат жоқ")
    if text.strip():
        x("INSERT INTO comments(lesson_id,user_id,text,created_at) VALUES(?,?,?,?)", (lid, u["user_id"], text.strip()[:2000], now()))
    return back(f"/lesson/{lid}")


@app.post("/comment/{cid}/delete")
def comment_del(cid: int, r: Request, csrf: str = Form("")):
    u = need(r, csrf=csrf)
    c = q("SELECT c.*, s.created_by st_owner, l.id lid FROM comments c JOIN lessons l ON l.id=c.lesson_id "
          "JOIN streams s ON s.id=l.stream_id WHERE c.id=?", (cid,), one=True)
    if not c:
        raise HTTPException(404, "Табылмады")
    if c["user_id"] == u["user_id"] or u["role"] == "owner" or (u["role"] == "admin" and c["st_owner"] == u["user_id"]):
        x("DELETE FROM comments WHERE id=?", (cid,))
    return back(f"/lesson/{c['lid']}")


@app.post("/lesson/{lid}/edit")
def lesson_edit(lid: int, r: Request, csrf: str = Form(""), title: str = Form(""), descr: str = Form(""), body: str = Form(None)):
    u = need(r, STAFF, csrf)
    l = get_lesson(lid)
    if not (u["role"] == "owner" or l["st_owner"] == u["user_id"]):
        raise HTTPException(403, "Рұқсат жоқ")
    if not title.strip():
        return back(f"/lesson/{lid}", "Атауын жазыңыз", True)
    new_body = body[:100000] if (l["kind"] == "article" and body is not None and body.strip()) else l["body"]
    x("UPDATE lessons SET title=?, descr=?, body=? WHERE id=?", (title.strip()[:200], descr.strip()[:5000], new_body, lid))
    return back(f"/lesson/{lid}", "Сақталды")


@app.post("/lesson/{lid}/delete")
def lesson_delete(lid: int, r: Request, csrf: str = Form("")):
    u = need(r, STAFF, csrf)
    l = get_lesson(lid)
    if not (u["role"] == "owner" or l["st_owner"] == u["user_id"]):
        raise HTTPException(403, "Рұқсат жоқ")
    remove_file(l["file"])
    x("DELETE FROM lessons WHERE id=?", (lid,))
    return back(f"/stream/{l['stream_id']}", "Сабақ өшірілді")


@app.get("/media/{lid}")
def media(lid: int, r: Request):
    u = current(r)
    if not u or (not u["accepted_at"]):
        raise HTTPException(401, "Кіру керек")
    if r.headers.get("sec-fetch-dest", "video") in ("document", "iframe", "embed", "object"):
        raise HTTPException(403, "Тікелей ашуға болмайды")
    l = q("SELECT * FROM lessons WHERE id=?", (lid,), one=True)
    if not l or l["kind"] != "video" or not l["file"] or not can_see_lesson(u, l):
        raise HTTPException(404, "Табылмады")
    path = os.path.join(VID_DIR, os.path.basename(l["file"]))
    if not os.path.exists(path):
        raise HTTPException(404, "Файл табылмады")
    return FileResponse(path, media_type=l["mime"] or "video/mp4",
                        headers={"Cache-Control": "private, no-store", "Content-Disposition": "inline",
                                 "X-Content-Type-Options": "nosniff"})


@app.post("/api/hb")
async def heartbeat(r: Request):
    u = current(r)
    if not u:
        return JSONResponse({"ok": False}, 401)
    if not hmac.compare_digest(r.headers.get("x-csrf", ""), u["csrf"]):
        return JSONResponse({"ok": False}, 403)
    try:
        d = await r.json()
        lid, pos, dur = int(d["l"]), max(0.0, float(d["pos"])), max(0.0, float(d.get("dur") or 0))
    except Exception:
        return JSONResponse({"ok": False}, 400)
    if dur != dur or dur == float("inf"):
        dur = 0.0
    l = q("SELECT * FROM lessons WHERE id=?", (lid,), one=True)
    if not l or not can_see_lesson(u, l):
        return JSONResponse({"ok": False}, 403)
    v = q("SELECT * FROM views WHERE user_id=? AND lesson_id=?", (u["user_id"], lid), one=True)
    if not v:
        x("INSERT INTO views(user_id,lesson_id,max_pos,dur,watched,updated_at) VALUES(?,?,?,?,?,?)", (u["user_id"], lid, pos, dur, 0, now()))
    else:
        gap = now() - v["updated_at"]
        inc = min(20, gap) if gap >= 10 else 0
        x("UPDATE views SET max_pos=?, dur=?, watched=watched+?, updated_at=? WHERE user_id=? AND lesson_id=?",
          (max(v["max_pos"], pos), dur or v["dur"], inc, now() if inc else v["updated_at"], u["user_id"], lid))
    return JSONResponse({"ok": True})


# ============================================================ ADMIN: USERS
LOGIN_RE = re.compile(r"^[a-z0-9_.\-]{3,32}$")


def devices(uid):
    rows = q("SELECT * FROM sessions WHERE user_id=? AND forgot=0 ORDER BY last_seen DESC", (uid,))
    d = {}
    for s in rows:
        k = s["device_id"]
        if k not in d:
            d[k] = dict(id=k, ua=s["ua"], ip=s["ip"], loc=", ".join(filter(None, [s["city"], s["country"]])),
                        first=s["created_at"], last=s["last_seen"], active=0, live=0, ips=set(), locs=set())
        o = d[k]
        o["first"] = min(o["first"], s["created_at"])
        o["ips"].add(s["ip"] or "")
        if s["city"] or s["country"]:
            o["locs"].add(", ".join(filter(None, [s["city"], s["country"]])))
        if not s["revoked"]:
            o["active"] += 1
            if now() - s["last_seen"] < ACTIVE_WINDOW:
                o["live"] = 1
    return list(d.values())


def device_table(devs, act=None):
    trs = ""
    for d in devs:
        stt = ('<span class="tag g">қазір онлайн</span>' if d["live"] else
               '<span class="tag y">сессия ашық</span>' if d["active"] else '<span class="tag">шыққан</span>')
        name = ua_name(d["ua"])
        icon = "📱" if ("iPhone" in name or "Android" in name) else "💻"
        loc = " / ".join(sorted(d["locs"])) or d["loc"] or "анықталмады"
        ips = ", ".join(sorted(filter(None, d["ips"]))) or "—"
        acts = ""
        if act:
            ex = f'<input type="hidden" name="device" value="{html.escape(d["id"])}">'
            acts = f'<td class="nw">{act("devkick", "Шығару", "gray sm", ex)} {act("devdel", "Өшіру", "red sm", ex)}</td>'
        trs += (f'<tr><td>{icon} <b>{e(name)}</b><br><span class="mut">ID {html.escape(d["id"][:8])}</span></td>'
                f'<td>{e(ips)}</td><td>📍 {e(loc)}</td><td>{fmt(d["first"])}</td><td>{fmt(d["last"])}</td><td>{stt}</td>{acts}</tr>')
    head = ["Құрылғы", "IP", "Өңір", "Алғаш кірген", "Соңғы әрекет", "Күйі"] + ([""] if act else [])
    return table(head, trs) if devs else '<div class="card empty"><b>Құрылғы жоқ</b>Бұл аккаунтқа әлі ешкім кірмеген.</div>'


ROWLINK_JS = ("<script>document.querySelectorAll('tr.rl').forEach(function(r){r.addEventListener('click',function(ev){"
              "if(ev.target.closest('a,button,input,form'))return;location.href=r.dataset.href})})</script>")
GP_JS = ("<script>function gp(i){var c='abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789',a=new Uint32Array(10),s='';"
         "crypto.getRandomValues(a);for(var k=0;k<a.length;k++)s+=c[a[k]%c.length];document.getElementById(i||'npw').value=s}</script>")


@app.get("/admin/users")
def users_list(r: Request):
    u = need(r, STAFF)
    rows = q("SELECT * FROM users ORDER BY (role='owner') DESC, (role='admin') DESC, id DESC")
    enr = {}
    for row in q("SELECT e.user_id, s.title FROM enroll e JOIN streams s ON s.id=e.stream_id ORDER BY s.id"):
        enr.setdefault(row["user_id"], []).append(row["title"])
    mine = my_streams(u)
    pre = r.query_params.get("stream")
    pre_ids = {int(pre)} if pre and pre.isdigit() else set()
    body = msg_from(r) + ('<div class="ph"><div><h1>Қолданушылар</h1><p class="mut">Аккаунт ашқанда студенттің қай ағынға кіретінін таңдаңыз.</p></div>'
                          '<button type="button" onclick="tg(\'nu\')">+ Жаңа аккаунт</button></div>')
    role_sel = ('<label class="fl">Рөлі</label><select name="role" id="nrole"><option value="student">Студент</option><option value="admin">Админ</option></select>'
                if u["role"] == "owner" else '<input type="hidden" name="role" value="student">')
    body += (f'<div class="card collapse{" on" if pre_ids else ""}" id="nu"><h3>Жаңа аккаунт</h3><form method="post" action="/admin/users">{cs(u)}'
             f'<div class="two"><div><label class="fl">Аты-жөні</label><input name="name" required placeholder="Мысалы: Айгерім Сейітова"></div>'
             f'<div><label class="fl">Логин</label><input name="login" required autocapitalize="none" pattern="[A-Za-z0-9_.\\-]{{3,32}}" placeholder="aigerim"></div></div>'
             f'<p class="hint" style="margin-top:-10px">Логин: латын әріп, сан, _ . - (3–32 таңба)</p>'
             f'<label class="fl">Пароль</label><div class="pwrow"><input name="password" id="npw" required minlength="8" autocomplete="new-password" placeholder="Кемінде 8 таңба">'
             f'<button type="button" class="gray" onclick="gp()">🎲 Құрастыру</button></div>'
             f'{role_sel}<div id="stb"><label class="fl">Қай ағынға кіреді</label><p class="hint" style="margin:0 0 4px">Студент тек белгіленген ағындардың сабақтарын көреді.</p>'
             f'{stream_picks(mine, pre_ids)}</div>'
             f'<div class="row"><button>Аккаунт ашу</button><button type="button" class="gray" onclick="tg(\'nu\')">Болдырмау</button></div></form></div>')
    trs = ""
    for t in rows:
        nd = len(devices(t["id"]))
        stt = '<span class="tag r">бұғатталған</span>' if t["blocked"] else '<span class="tag g">белсенді</span>'
        rl = {"owner": "👑 бас админ", "admin": "🛡 админ", "student": "студент"}.get(t["role"], t["role"])
        flag = f'<span class="tag r">{nd}</span>' if nd >= 2 else str(nd)
        sts = ('<div class="schips">' + "".join(f'<span class="tag">{e(x_)}</span>' for x_ in enr.get(t["id"], [])) + "</div>"
               if enr.get(t["id"]) else ('<span class="mut">ағын жоқ</span>' if t["role"] == "student" else '<span class="mut">—</span>'))
        av = f'<span class="av">{html.escape((t["name"] or t["login"])[:1].upper())}</span>'
        if t["role"] == "owner":
            trs += (f'<tr><td>{av}{e(t["name"])}</td><td>{e(t["login"])}</td><td>{rl}</td><td>{sts}</td><td>{stt}</td><td>{flag}</td>'
                    f'<td><a class="btn sm gray" href="/account">Профиль</a></td></tr>')
        else:
            href = f'/admin/user/{t["id"]}'
            trs += (f'<tr class="rl" data-href="{href}"><td>{av}<a href="{href}">{e(t["name"])}</a></td><td>{e(t["login"])}</td><td>{rl}</td>'
                    f'<td>{sts}</td><td>{stt}</td><td>{flag}</td><td class="nw"><a class="btn sm" href="{href}">Ашу →</a></td></tr>')
    js = ("<script>function gp(){var c='abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789',a=new Uint32Array(10),s='';"
          "crypto.getRandomValues(a);for(var i=0;i<a.length;i++)s+=c[a[i]%c.length];document.getElementById('npw').value=s}"
          "var rs=document.getElementById('nrole');if(rs)rs.onchange=function(){document.getElementById('stb').style.display=rs.value==='admin'?'none':''}</script>")
    return page(u, "Қолданушылар", body + table(["Аты", "Логин", "Рөлі", "Ағындары", "Күйі", "Құрылғы", ""], trs)
                + '<p class="mut">Аккаунтты басқару үшін жолды немесе «Ашу →» батырмасын басыңыз.</p>' + TOGGLE_JS + js + ROWLINK_JS)


@app.post("/admin/users")
def users_create(r: Request, csrf: str = Form(""), name: str = Form(""), login: str = Form(""), password: str = Form(""),
                 role: str = Form("student"), streams: list[int] = Form(default=[])):
    u = need(r, STAFF, csrf)
    lg = login.strip().lower()
    if not LOGIN_RE.match(lg):
        return back("/admin/users", "Логин жарамсыз", True)
    if len(password) < 8:
        return back("/admin/users", "Пароль тым қысқа", True)
    if q("SELECT 1 FROM users WHERE login=?", (lg,), one=True):
        return back("/admin/users", "Бұл логин бос емес", True)
    role = "admin" if (role == "admin" and u["role"] == "owner") else "student"
    uid = x("INSERT INTO users(login,name,pw_hash,role,created_by,created_at) VALUES(?,?,?,?,?,?)",
            (lg, name.strip()[:100], hash_pw(password), role, u["user_id"], now()))
    n = 0
    if role == "student":
        allowed = {st["id"] for st in my_streams(u)}
        for sid in set(streams) & allowed:
            x("INSERT OR IGNORE INTO enroll(stream_id,user_id) VALUES(?,?)", (sid, uid))
            n += 1
    return back("/admin/users", f"Аккаунт ашылды: {lg}" + (f" · {n} ағынға қосылды" if n else ""))


@app.get("/admin/user/{tid}")
def user_card(tid: int, r: Request):
    u = need(r, STAFF)
    t = q("SELECT * FROM users WHERE id=?", (tid,), one=True)
    if not t:
        raise HTTPException(404, "Қолданушы табылмады")
    if t["role"] == "owner":
        raise HTTPException(403, "Бас админ карточкасы жабық")
    ed = can_edit_user(u, t)
    devs = devices(tid)
    base = f"/admin/user/{tid}"

    def act(a, label, cls="", extra="", confirm=""):
        oc = f' onsubmit="return confirm(\'{confirm}\')"' if confirm else ""
        return f'<form method="post" action="{base}/{a}" style="display:inline"{oc}>{cs(u)}{extra}<button class="{cls}">{label}</button></form>'

    enrolled = q("SELECT s.id, s.title FROM streams s JOIN enroll e ON e.stream_id=s.id WHERE e.user_id=? ORDER BY s.id DESC", (tid,))
    vw = q("SELECT COUNT(*) c, COALESCE(SUM(watched),0) w FROM views WHERE user_id=?", (tid,), one=True)
    last = q("SELECT MAX(last_seen) m FROM sessions WHERE user_id=?", (tid,), one=True)["m"]
    creator = q("SELECT login FROM users WHERE id=?", (t["created_by"],), one=True) if t["created_by"] else None
    nlive = sum(d["live"] for d in devs)
    is_admin = t["role"] == "admin"

    role_tag = '<span class="tag y">🛡 админ</span>' if is_admin else '<span class="tag">студент</span>'
    st_tag = '<span class="tag r">⛔ бұғатталған</span>' if t["blocked"] else '<span class="tag g">белсенді</span>'
    lock_tag = '<span class="tag">🔒 бір құрылғыға байланған</span>' if t["lock_device"] else ""
    body = msg_from(r) + '<a class="crumb" href="/admin/users">← Қолданушылар</a>'
    body += (f'<div class="ph"><div class="uh"><span class="bigav">{html.escape((t["name"] or t["login"])[:1].upper())}</span><div>'
             f'<h1>{e(t["name"])}</h1><div class="chips"><span class="chip">логин: <b>{e(t["login"])}</b></span>{role_tag}{st_tag}{lock_tag}</div></div></div></div>')
    if t["blocked"]:
        body += f'<div class="err"><b>Аккаунт бұғатталған.</b> Қолданушы кірмек болғанда мына хабарды көреді: «{e(blocked_msg(t["block_reason"]))}»</div>'
    if nlive >= 2:
        body += f'<div class="err"><b>Қазір {nlive} құрылғыдан бір мезгілде онлайн.</b> Аккаунтты бірнеше адам қолданып жүрген болуы мүмкін.</div>'
    elif len(devs) >= 2:
        body += f'<div class="err">Бұл аккаунтқа {len(devs)} түрлі құрылғыдан кірген. «Құрылғылар» бөлімінен тексеріңіз.</div>'
    if not ed:
        body += '<div class="note">Сіз бұл аккаунтты тек көре аласыз. Админ аккаунттарын тек бас админ басқарады.</div>'
    body += ('<div class="grid">' + "".join(f'<div class="stat"><div class="k">{k}</div><div class="v" style="font-size:20px">{v}</div></div>' for k, v in [
        ("Тіркелген", fmt(t["created_at"])[:10]), ("Ағын", len(enrolled) if not is_admin else "—"), ("Ашқан сабақ", vw["c"]),
        ("Көру уақыты", f'{int(vw["w"] // 60)} мин'), ("Соңғы кіру", fmt(last))]) + "</div>")

    tabs = [("info", "Ақпарат"), ("devices", f"Құрылғылар ({len(devs)})")]
    if ed:
        tabs += [("access", "Пароль және логин"), ("manage", "Басқару")]
    body += '<div class="tabs" style="margin-top:18px">' + "".join(f'<a href="#{k}">{v}</a>' for k, v in tabs) + "</div>"

    # --- info
    if is_admin:
        own_st = q("SELECT title FROM streams WHERE created_by=? ORDER BY id DESC", (tid,))
        info = ('<div class="card"><h3>Админнің ағындары</h3><p class="mut" style="margin-top:0">Админ өзі ашқан ағындарды басқарады.</p>'
                + ('<div class="schips">' + "".join(f'<span class="tag">{e(x_["title"])}</span>' for x_ in own_st) + "</div>" if own_st else '<p class="mut">Әзірге ағын ашпаған.</p>')
                + "</div>")
    elif ed:
        cur = {row["id"] for row in enrolled}
        info = (f'<div class="card"><h3>Қай ағында оқиды</h3><p class="mut" style="margin-top:0">Студент тек белгіленген ағындардың сабақтарын көреді.</p>'
                f'<form method="post" action="{base}/streams">{cs(u)}{stream_picks(my_streams(u), cur)}<button>Сақтау</button></form></div>')
    else:
        info = ('<div class="card"><h3>Қай ағында оқиды</h3>' + ('<div class="schips">' + "".join(f'<span class="tag">{e(x_["title"])}</span>' for x_ in enrolled) + "</div>"
                if enrolled else '<p class="mut">Ағынға қосылмаған.</p>') + "</div>")
    info += (f'<div class="card"><h3>Аккаунт туралы</h3><p style="margin:0">Аккаунтты ашқан: <b>{e(creator["login"]) if creator else "—"}</b> · {fmt(t["created_at"])}<br>'
             f'Ережелермен келіскен: <b>{fmt(t["accepted_at"]) if t["accepted_at"] else "әлі келіспеген"}</b></p></div>')
    body += f'<div class="tab" id="t-info">{info}</div>'

    # --- devices
    dv = '<p class="mut" style="margin-top:0">Әр құрылғы қай браузерден, қай IP-ден және қай өңірден кіргені көрсетілген. Өңір IP бойынша шамамен анықталады (VPN болса дәл емес).</p>'
    dv += device_table(devs, act if ed else None)
    if ed:
        dv += ('<div class="acts" style="margin-top:6px">'
               f'<div class="act"><span><b>Барлық құрылғыдан шығару</b><span class="mut">Қолданушы барлық құрылғыдан шығарылады, қайта кіруі керек болады.</span></span>{act("kick", "Шығару", "gray")}</div>'
               + (f'<div class="act"><span><b>Құрылғыға байлауды алу</b><span class="mut">Қазір аккаунт тек бұрынғы құрылғыдан кіре алады.</span></span>{act("unlock", "Байлауды алу", "gray")}</div>'
                  if t["lock_device"] else
                  f'<div class="act"><span><b>Бір құрылғыға байлау</b><span class="mut">Тізімдегі құрылғылардан басқа жаңа құрылғыдан кіруге болмайды.</span></span>{act("lock", "Байлау", "gray")}</div>')
               + f'<div class="act"><span><b>Құрылғылар тізімін тазалау</b><span class="mut">Тізім тазаланады, барлық сессия жабылады. Келесі кірген құрылғы бірінші болып саналады.</span></span>'
               f'{act("forget", "Тазалау", "gray", confirm="Құрылғылар тізімі тазаланады. Жалғастырасыз ба?")}</div></div>')
    body += f'<div class="tab" id="t-devices">{dv}</div>'

    if ed:
        # --- access
        body += (f'<div class="tab" id="t-access"><div class="card"><h3>Жаңа пароль орнату</h3>'
                 f'<p class="mut" style="margin-top:0">Пароль ауыстырылған соң қолданушы <b>барлық құрылғыдан шығарылады</b> және жаңа парольмен қайта кіруі керек. Бөтен адам кіре алмайды.</p>'
                 f'<form method="post" action="{base}/password">{cs(u)}<label class="fl">Жаңа пароль</label><div class="pwrow">'
                 f'<input name="password" id="npw" minlength="8" required placeholder="Кемінде 8 таңба" autocomplete="new-password">'
                 f'<button type="button" class="gray" onclick="gp()">🎲 Құрастыру</button></div><button>Парольді ауыстыру</button></form></div>'
                 f'<div class="card"><h3>Аты-жөні және логин</h3><form method="post" action="{base}/profile">{cs(u)}<div class="two">'
                 f'<div><label class="fl">Аты-жөні</label><input name="name" value="{html.escape(t["name"])}" required></div>'
                 f'<div><label class="fl">Логин</label><input name="login" value="{html.escape(t["login"])}" required autocapitalize="none"></div></div>'
                 f'<button>Сақтау</button></form></div></div>')
        # --- manage
        mg = '<div class="card"><h3>Рөлі</h3>'
        if u["role"] == "owner":
            if is_admin:
                mg += (f'<div class="act"><span><b>Қазір: 🛡 админ</b><span class="mut">Админнен алсаңыз, қарапайым студент болады: аккаунт ашу, ағын мен сабақ жасау мүмкіндігі жабылады.</span></span>'
                       f'{act("role", "Админнен алу", "gray", confirm="Админ құқығы алынады. Жалғастырасыз ба?")}</div>')
            else:
                mg += (f'<div class="act"><span><b>Қазір: студент</b><span class="mut">Админ болса: студент аккаунтын ашады, ағын және сабақ жасайды, қауіпсіздік бетін көреді.</span></span>'
                       f'{act("role", "Админ ету", "", confirm="Бұл аккаунт админ болады. Жалғастырасыз ба?")}</div>')
        else:
            mg += '<p class="mut" style="margin:0">Рөлді (админ ету, админнен алу) тек бас админ өзгерте алады.</p>'
        mg += "</div>"
        if t["blocked"]:
            mg += (f'<div class="card danger"><h3>Аккаунт бұғатталған</h3><p class="mut" style="margin-top:0">Себебі: {e(t["block_reason"] or BLOCK_DEFAULT)}</p>'
                   f'{act("unblock", "Бұғаттан шығару", "green")}</div>')
        else:
            mg += (f'<div class="card"><h3>Аккаунтты бұғаттау</h3><p class="mut" style="margin-top:0">Бұғатталған соң қолданушы барлық құрылғыдан шығарылады. '
                   f'Кірмек болғанда «Аккаунтыңыз уақытша бұғатталып, тексеріске жіберілді. Себебі: …» деген хабарды көреді.</p>'
                   f'<form method="post" action="{base}/block">{cs(u)}<label class="fl">Себебі (қолданушыға көрінеді)</label>'
                   f'<textarea name="reason" style="min-height:70px">{html.escape(BLOCK_DEFAULT)}</textarea><button class="red">Бұғаттау</button></form></div>')
        mg += (f'<div class="card danger"><h3>Аккаунтты өшіру</h3><p class="mut" style="margin-top:0">Аккаунт, оның пікірлері мен көру тарихы біржола өшіріледі. Растау үшін өшіру кодын жазыңыз.</p>'
               f'<form method="post" action="{base}/delete" class="row" onsubmit="return confirm(\'Аккаунт біржола өшіріледі. Жалғастырасыз ба?\')">{cs(u)}'
               f'<input name="code" type="password" inputmode="numeric" autocomplete="off" placeholder="Өшіру коды" required style="max-width:200px;margin:0">'
               f'<button class="red">Аккаунтты өшіру</button></form></div>')
        body += f'<div class="tab" id="t-manage">{mg}</div>'
    return page(u, t["name"], body + TABS_JS + GP_JS)


@app.post("/admin/user/{tid}/{action}")
def user_action(tid: int, action: str, r: Request, csrf: str = Form(""), name: str = Form(""), login: str = Form(""),
                password: str = Form(""), device: str = Form(""), streams: list[int] = Form(default=[]),
                reason: str = Form(""), code: str = Form("")):
    u = need(r, STAFF, csrf)
    t = q("SELECT * FROM users WHERE id=?", (tid,), one=True)
    if not can_edit_user(u, t):
        raise HTTPException(403, "Рұқсат жоқ")
    url = f"/admin/user/{tid}"
    if action == "streams":
        if t["role"] != "student":
            return back(url, "Ағын тек студентке беріледі", True)
        allowed = {st["id"] for st in my_streams(u)}
        c = db()
        try:
            for sid in allowed:
                c.execute("DELETE FROM enroll WHERE stream_id=? AND user_id=?", (sid, tid))
            for sid in set(streams) & allowed:
                c.execute("INSERT OR IGNORE INTO enroll(stream_id,user_id) VALUES(?,?)", (sid, tid))
            c.commit()
        finally:
            c.close()
        return back(url + "#info", "Ағындар сақталды")
    if action == "profile":
        lg = login.strip().lower()
        if not LOGIN_RE.match(lg):
            return back(url + "#access", "Логин жарамсыз", True)
        if q("SELECT 1 FROM users WHERE login=? AND id!=?", (lg, tid), one=True):
            return back(url + "#access", "Бұл логин бос емес", True)
        x("UPDATE users SET name=?, login=? WHERE id=?", (name.strip()[:100], lg, tid))
        return back(url + "#access", "Сақталды")
    if action == "password":
        if len(password) < 8:
            return back(url + "#access", "Пароль тым қысқа (кемінде 8 таңба)", True)
        x("UPDATE users SET pw_hash=? WHERE id=?", (hash_pw(password), tid))
        x("UPDATE sessions SET revoked=1 WHERE user_id=?", (tid,))
        return back(url + "#access", "Пароль ауыстырылды. Қолданушы барлық құрылғыдан шығарылды, енді жаңа парольмен кіреді.")
    if action == "block":
        x("UPDATE users SET blocked=1, block_reason=? WHERE id=?", (reason.strip()[:300] or BLOCK_DEFAULT, tid))
        x("UPDATE sessions SET revoked=1 WHERE user_id=?", (tid,))
        return back(url + "#manage", "Аккаунт бұғатталды, барлық құрылғыдан шығарылды")
    if action == "unblock":
        x("UPDATE users SET blocked=0, block_reason='' WHERE id=?", (tid,))
        return back(url + "#manage", "Бұғаттан шықты")
    if action in ("lock", "unlock"):
        x("UPDATE users SET lock_device=? WHERE id=?", (1 if action == "lock" else 0, tid))
        return back(url + "#devices", "Бір құрылғыға байланды" if action == "lock" else "Байлау алынды")
    if action == "kick":
        x("UPDATE sessions SET revoked=1 WHERE user_id=?", (tid,))
        return back(url + "#devices", "Барлық құрылғыдан шығарылды")
    if action == "forget":
        x("UPDATE sessions SET revoked=1, forgot=1 WHERE user_id=?", (tid,))
        return back(url + "#devices", "Құрылғылар тізімі тазаланды")
    if action == "devkick":
        x("UPDATE sessions SET revoked=1 WHERE user_id=? AND device_id=?", (tid, device))
        return back(url + "#devices", "Құрылғыдан шығарылды")
    if action == "devdel":
        x("UPDATE sessions SET revoked=1, forgot=1 WHERE user_id=? AND device_id=?", (tid, device))
        return back(url + "#devices", "Құрылғы тізімнен өшірілді")
    if action == "role":
        if u["role"] != "owner":
            raise HTTPException(403, "Тек бас админ")
        new_role = "student" if t["role"] == "admin" else "admin"
        x("UPDATE users SET role=? WHERE id=?", (new_role, tid))
        if new_role == "admin":
            x("DELETE FROM enroll WHERE user_id=?", (tid,))
        return back(url + "#manage", "Енді бұл аккаунт админ" if new_role == "admin" else "Админ құқығы алынды, енді студент")
    if action == "delete":
        if not DELETE_CODE or not hmac.compare_digest(code.strip().encode(), DELETE_CODE.encode()):
            return back(url + "#manage", "Өшіру коды қате. Аккаунт өшірілген жоқ.", True)
        x("UPDATE streams SET created_by=? WHERE created_by=?", (u["user_id"], tid))
        x("DELETE FROM users WHERE id=?", (tid,))
        return back("/admin/users", "Аккаунт өшірілді")
    raise HTTPException(404, "Әрекет табылмады")


# ============================================================ ADMIN: SECURITY
@app.get("/admin/security")
def security(r: Request):
    u = need(r, STAFF)
    rows = []
    for t in q("SELECT * FROM users WHERE role!='owner' ORDER BY name"):
        devs = devices(t["id"])
        if len(devs) < 2:
            continue
        live = sum(d["live"] for d in devs)
        ips = set().union(*[d["ips"] for d in devs]) - {""}
        locs = set().union(*[d["locs"] for d in devs])
        last = max(d["last"] for d in devs)
        rows.append((live, len(devs), t, ips, locs, last))
    rows.sort(key=lambda z: (-z[0], -z[1]))
    body = ("<h1>Қауіпсіздік</h1><p class='mut'>2 және одан көп құрылғыдан кірген аккаунттар. "
            "Қызыл белгі: соңғы 10 минутта екі құрылғы бір мезгілде белсенді.</p>")
    if not rows:
        body += '<div class="card">Күдікті аккаунт жоқ 👍</div>'
    else:
        trs = ""
        for live, n, t, ips, locs, last in rows:
            lv = f'<span class="tag r">{live} бір мезгілде</span>' if live >= 2 else str(live)
            names = ", ".join(sorted({ua_name(d["ua"]) for d in devices(t["id"])}))
            trs += (f'<tr class="sx"><td><span class="chev">▸</span> <b>{e(t["name"])}</b><br><span class="mut">&nbsp;&nbsp;&nbsp;&nbsp;{e(t["login"])}</span></td>'
                    f'<td><b>{n}</b><br><span class="mut">{e(names)}</span></td><td>{lv}</td>'
                    f'<td>{e(", ".join(sorted(ips)))}</td><td>{e(" / ".join(sorted(locs)) or "—")}</td><td>{fmt(last)}</td></tr>'
                    f'<tr class="sd" hidden><td colspan="6">{device_table(devices(t["id"]))}'
                    f'<a class="btn sm" href="/admin/user/{t["id"]}#devices">Толық карточка және әрекеттер →</a></td></tr>')
        body += table(["Қолданушы", "Құрылғы", "Қазір онлайн", "IP", "Өңірлер", "Соңғы әрекет"], trs)
        body += ("<p class='mut'>Жолды басып, қай құрылғылардан және қай өңірлерден кіргенін көріңіз.</p>"
                 "<script>document.querySelectorAll('tr.sx').forEach(function(r){r.addEventListener('click',function(ev){"
                 "if(ev.target.closest('a'))return;r.classList.toggle('open');var n=r.nextElementSibling;n.hidden=!n.hidden})})</script>")
    return page(u, "Қауіпсіздік", body)


# ============================================================ ADMIN: ANALYTICS
@app.get("/admin/analytics")
def analytics(r: Request):
    u = need(r, STAFF)
    own = u["role"] != "owner"
    a = (u["user_id"],) if own else ()
    w = "WHERE s.created_by=? " if own else ""
    lessons = q("SELECT l.id,l.title,l.kind,s.title st, "
                "(SELECT COUNT(*) FROM views v JOIN users x ON x.id=v.user_id WHERE v.lesson_id=l.id AND x.role='student') viewers, "
                "(SELECT COALESCE(SUM(v.watched),0) FROM views v JOIN users x ON x.id=v.user_id WHERE v.lesson_id=l.id AND x.role='student') watched, "
                "(SELECT COALESCE(AVG(CASE WHEN v.dur>0 THEN MIN(1.0,v.max_pos/v.dur) END),0) FROM views v JOIN users x ON x.id=v.user_id "
                " WHERE v.lesson_id=l.id AND x.role='student') comp, "
                "(SELECT COUNT(*) FROM comments c WHERE c.lesson_id=l.id) cm "
                "FROM lessons l JOIN streams s ON s.id=l.stream_id " + w + "ORDER BY s.id, l.id", a)
    scope = "AND u.id IN (SELECT e.user_id FROM enroll e JOIN streams s ON s.id=e.stream_id WHERE s.created_by=?)" if own else ""
    studs = q("SELECT u.id,u.name,u.login, (SELECT COUNT(*) FROM enroll e WHERE e.user_id=u.id) st, "
              "(SELECT COUNT(*) FROM views v WHERE v.user_id=u.id) ls, (SELECT COALESCE(SUM(watched),0) FROM views v WHERE v.user_id=u.id) wt, "
              "(SELECT MAX(last_seen) FROM sessions s WHERE s.user_id=u.id) la FROM users u WHERE u.role='student' " + scope + " ORDER BY wt DESC", a)
    online = q("SELECT COUNT(DISTINCT s.user_id) c FROM sessions s WHERE s.revoked=0 AND s.last_seen>? "
               + ("AND s.user_id IN (SELECT e.user_id FROM enroll e JOIN streams st ON st.id=e.stream_id WHERE st.created_by=?)" if own else ""),
               (now() - ACTIVE_WINDOW,) + a, one=True)["c"]
    if own:
        cards = [("Студент", len(studs)), ("Қазір онлайн", online), ("Сабақ", len(lessons)), ("Пікір", sum(l["cm"] for l in lessons))]
    else:
        cards = [("Студент", q("SELECT COUNT(*) c FROM users WHERE role='student'", one=True)["c"]),
                 ("Админ", q("SELECT COUNT(*) c FROM users WHERE role='admin'", one=True)["c"]),
                 ("Қазір онлайн", online),
                 ("Кіру (7 күн)", q("SELECT COUNT(*) c FROM sessions WHERE created_at>?", (now() - 7 * 86400,), one=True)["c"]),
                 ("Сабақ", len(lessons)), ("Пікір", q("SELECT COUNT(*) c FROM comments", one=True)["c"])]
    body = "<h1>Аналитика</h1>" + ('<p class="mut">Сіз тек өз ағындарыңыздың деректерін көресіз.</p>' if own else "")
    body += ('<div class="grid">' + "".join(
        f'<div class="stat"><div class="k">{k}</div><div class="v">{v}</div></div>'
        for k, v in cards) + "</div>")
    body += "<h2>Сабақтар</h2>" + table(["Ағын", "Сабақ", "Көрген студент", "Көру уақыты", "Орташа аяқталуы", "Пікір"], "".join(
        f'<tr><td>{e(l["st"])}</td><td><a href="/lesson/{l["id"]}">{"🎬" if l["kind"] == "video" else "📄"} {e(l["title"])}</a></td>'
        f'<td>{l["viewers"]}</td><td>{int(l["watched"] // 60)} мин</td><td>{int(l["comp"] * 100) if l["kind"] == "video" else "—"}'
        f'{"%" if l["kind"] == "video" else ""}</td><td>{l["cm"]}</td></tr>' for l in lessons))
    body += "<h2>Студенттер</h2>" + table(["Студент", "Ағын", "Ашқан сабақ", "Көру уақыты", "Соңғы кіру"], "".join(
        f'<tr><td><a href="/admin/user/{s["id"]}">{e(s["name"])}</a> <span class="mut">{e(s["login"])}</span></td><td>{s["st"]}</td>'
        f'<td>{s["ls"]}</td><td>{int(s["wt"] // 60)} мин</td><td>{fmt(s["la"])}</td></tr>' for s in studs))
    return page(u, "Аналитика", body)


# ============================================================ OWNER: RULES TEXT
@app.get("/admin/rules")
def rules_edit(r: Request):
    u = need(r, ("owner",))
    return page(u, "Ережелер мәтіні", msg_from(r) + f'<h1>Ережелер мәтіні</h1><div class="card"><p class="mut">«## Тақырып» бөлім атауы, «- » тізім элементі. '
                f'Заңгерге тексертіп алған жөн.</p><form method="post" action="/admin/rules">{cs(u)}'
                f'<textarea name="text" style="min-height:420px">{html.escape(get_setting("rules", DEFAULT_RULES))}</textarea>'
                f'<button>Сақтау</button></form></div>')


@app.post("/admin/rules")
def rules_save(r: Request, csrf: str = Form(""), text: str = Form("")):
    need(r, ("owner",), csrf)
    set_setting("rules", text.strip() or DEFAULT_RULES)
    return back("/admin/rules", "Сақталды")


def _static(name):
    path = os.path.join(STATIC_DIR, name)
    if not os.path.exists(path):
        raise HTTPException(404, "Табылмады")
    mt = "image/webp" if name.endswith(".webp") else "image/png"
    return FileResponse(path, media_type=mt, headers={"Cache-Control": "public, max-age=86400"})


@app.get("/favicon.png")
def favicon_png():
    return _static("favicon.png")


@app.get("/favicon.ico")
def favicon():
    return _static("favicon.png")


@app.get("/favicon-32.png")
def favicon32():
    return _static("favicon-32.png")


@app.get("/apple-touch-icon.png")
def apple_icon():
    return _static("apple-touch-icon.png")


@app.get("/logo-mark.png")
def logo_mark():
    return _static("logo-mark.png")


@app.get("/logo-full.webp")
def logo_full():
    return _static("logo-full.webp")


@app.get("/logo.png")
def logo_png():
    return _static("logo-512.png")


# ============================================================ TREDIS LANDING
def _chart_svg():
    import random
    rnd = random.Random(11)
    W, H, n = 600, 300, 46
    price, data = 100.0, []
    for i in range(n):
        drift = -0.55 if i < 16 else (0.15 if i < 20 else 0.62)
        o = price
        c = o + rnd.gauss(drift, 1.25)
        hi = max(o, c) + abs(rnd.gauss(0, .7))
        lo = min(o, c) - abs(rnd.gauss(0, .7))
        data.append((o, hi, lo, c))
        price = c
    vmin, vmax = min(d[2] for d in data), max(d[1] for d in data)
    pad = (vmax - vmin) * .12
    y = lambda v: round(H - 18 - (v - (vmin - pad)) / ((vmax + pad) - (vmin - pad)) * (H - 36), 1)
    cw = W / n
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Иллюстрация графика со свечами и сигналом на покупку">']
    for k in range(1, 5):
        gy = round(H * k / 5, 1)
        out.append(f'<line x1="0" y1="{gy}" x2="{W}" y2="{gy}" stroke="rgba(255,255,255,.05)"/>')
    low_i = min(range(n), key=lambda i: data[i][2])
    zx, zw = (low_i - 3) * cw, 7 * cw
    zt, zb = y(data[low_i][2] + 3.2), y(data[low_i][2] - .6)
    out.append(f'<rect x="{zx:.1f}" y="{zt}" width="{zw:.1f}" height="{zb - zt:.1f}" rx="6" fill="rgba(227,183,90,.12)" stroke="rgba(227,183,90,.45)" stroke-dasharray="4 4" class="sig"/>')
    out.append(f'<text x="{zx + 8:.1f}" y="{zt + 16}" fill="#e3b75a" font-size="11" font-family="Inter,sans-serif" font-weight="600" class="sig">MAX block</text>')
    for i, (o, hi, lo, c) in enumerate(data):
        x = i * cw + cw / 2
        col = "#26c281" if c >= o else "#ef5350"
        top, bot = y(max(o, c)), y(min(o, c))
        out.append(f'<g class="c" style="animation-delay:{i * 45}ms"><line x1="{x:.1f}" y1="{y(hi)}" x2="{x:.1f}" y2="{y(lo)}" stroke="{col}" stroke-width="1.2"/>'
                   f'<rect x="{x - cw * .32:.1f}" y="{top}" width="{cw * .64:.1f}" height="{max(1.5, bot - top):.1f}" rx="1.5" fill="{col}"/></g>')
    ema, pts, a = data[0][3], [], 2 / (9 + 1)
    for i, d in enumerate(data):
        ema = d[3] * a + ema * (1 - a)
        pts.append(f"{i * cw + cw / 2:.1f},{y(ema)}")
    out.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="#5cb6ff" stroke-width="2" stroke-linejoin="round" opacity=".85" class="sig"/>')
    bx, by = low_i * cw + cw / 2, y(data[low_i][2]) + 12
    out.append(f'<g class="sig"><path d="M{bx:.1f} {by - 6} l7 11 h-14z" fill="#26c281"/>'
               f'<rect x="{bx - 22:.1f}" y="{by + 10}" width="44" height="20" rx="6" fill="#26c281"/>'
               f'<text x="{bx:.1f}" y="{by + 24}" text-anchor="middle" fill="#04140c" font-size="11" font-weight="700" font-family="Inter,sans-serif">BUY</text></g>')
    lx, ly = (n - 1) * cw + cw / 2, y(data[-1][3])
    out.append(f'<g class="sig"><line x1="0" y1="{ly}" x2="{W}" y2="{ly}" stroke="rgba(92,182,255,.35)" stroke-dasharray="3 4"/>'
               f'<circle cx="{lx:.1f}" cy="{ly}" r="4" fill="#5cb6ff"/></g>')
    out.append("</svg>")
    return "".join(out)


import tredis_site

SITE_CHART = _chart_svg()
SITE_IMG = os.path.join(STATIC_DIR, "site")
SITE_TYPES = {".jpg": "image/jpeg", ".png": "image/png", ".svg": "image/svg+xml", ".pdf": "application/pdf", ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation", ".mp4": "video/mp4", ".vcf": "text/vcard"}


def _site(lang, page):
    html_ = tredis_site.render(lang, page, SITE_CHART)
    if html_ is None:
        raise HTTPException(404)
    return HTMLResponse(html_, headers={"Cache-Control": "no-cache"})


@app.get("/tredis")
def tredis():
    return _site("ru", "home")


@app.get("/tredis/img/{name}")
def tredis_img(name: str, request: Request):
    ext = os.path.splitext(name)[1].lower()
    path = os.path.join(SITE_IMG, os.path.basename(name))
    if ext not in SITE_TYPES or not os.path.isfile(path):
        raise HTTPException(404)
    cc = "no-cache" if ext in (".pdf", ".pptx") else "public, max-age=86400"
    if ext == ".mp4":
        return _video_range(path, request, cc)
    return FileResponse(path, media_type=SITE_TYPES[ext], headers={"Cache-Control": cc})


def _video_range(path, request, cc):
    size = os.path.getsize(path)
    rng = request.headers.get("range", "")
    m = re.match(r"bytes=(\d*)-(\d*)", rng)
    if not m or (not m.group(1) and not m.group(2)):
        return FileResponse(path, media_type="video/mp4", headers={"Cache-Control": cc, "Accept-Ranges": "bytes"})
    if m.group(1):
        start = int(m.group(1))
        end = int(m.group(2)) if m.group(2) else min(size - 1, start + 2 * 1024 * 1024 - 1)
    else:
        start = max(0, size - int(m.group(2)))
        end = size - 1
    end = min(end, size - 1)
    if start > end or start >= size:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
    with open(path, "rb") as fh:
        fh.seek(start)
        data = fh.read(end - start + 1)
    return Response(data, status_code=206, media_type="video/mp4",
                    headers={"Content-Range": f"bytes {start}-{end}/{size}", "Accept-Ranges": "bytes",
                             "Content-Length": str(len(data)), "Cache-Control": cc})


@app.get("/tredis/{lang}")
def tredis_lang(lang: str):
    return _site(lang, "home")


@app.get("/tredis/{lang}/{page}")
def tredis_page(lang: str, page: str):
    return _site(lang, page)


@app.post("/tredis/lead")
def tredis_lead(r: Request, name: str = Form(""), contact: str = Form(""), role: str = Form(""),
                message: str = Form(""), website: str = Form(""), lang: str = Form("ru")):
    home_ = "/tredis" if lang not in tredis_site.LANGS else f"/tredis/{lang}"
    ip = client_ip(r)
    if website:  # bot honeypot
        return RedirectResponse(home_ + "?sent=1#contact", 303)
    origin = r.headers.get("origin") or ""
    if origin and r.headers.get("host", "") not in origin:
        return RedirectResponse(home_ + "?sent=0#contact", 303)
    if throttled("lead:" + ip) or not name.strip() or not contact.strip():
        return RedirectResponse(home_ + "?sent=0#contact", 303)
    fail("lead:" + ip)
    x("INSERT INTO leads(name,contact,role,message,ip,created_at) VALUES(?,?,?,?,?,?)",
      (name.strip()[:80], contact.strip()[:80], role.strip()[:80], message.strip()[:1500], ip, now()))
    return RedirectResponse(home_ + "?sent=1#contact", 303)


@app.get("/admin/leads")
def leads_page(r: Request):
    u = need(r, ("owner",))
    rows = q("SELECT * FROM leads ORDER BY done, id DESC")
    body = msg_from(r) + ('<div class="ph"><div><h1>Заявки с лендинга TREDIS</h1><p class="mut">Форма на странице '
                          '<a href="/tredis" target="_blank">/tredis</a>. Новые сверху.</p></div></div>')
    if not rows:
        body += '<div class="card empty"><b>Заявок пока нет</b>Они появятся здесь, когда кто-то заполнит форму на лендинге.</div>'
    else:
        trs = ""
        for l in rows:
            st = '<span class="tag">обработана</span>' if l["done"] else '<span class="tag y">новая</span>'
            btn = (f'<form method="post" action="/admin/leads/{l["id"]}" style="display:inline">{cs(u)}'
                   f'<input type="hidden" name="op" value="{"undo" if l["done"] else "done"}"><button class="sm gray">{"Вернуть" if l["done"] else "Обработана"}</button></form> '
                   f'<form method="post" action="/admin/leads/{l["id"]}" style="display:inline" onsubmit="return confirm(\'Удалить заявку?\')">{cs(u)}'
                   f'<input type="hidden" name="op" value="del"><button class="sm red">Удалить</button></form>')
            trs += (f'<tr><td><b>{e(l["name"])}</b><br><span class="mut">{fmt(l["created_at"])}</span></td><td>{e(l["contact"])}</td>'
                    f'<td>{e(l["role"])}</td><td>{html.escape(l["message"] or "—").replace(chr(10), "<br>")}</td><td>{st}</td><td class="nw">{btn}</td></tr>')
        body += table(["Имя", "Контакт", "Кто", "Комментарий", "Статус", ""], trs)
    return page(u, "Заявки", body)


@app.post("/admin/leads/{lid}")
def leads_action(lid: int, r: Request, csrf: str = Form(""), op: str = Form("")):
    need(r, ("owner",), csrf)
    if op == "del":
        x("DELETE FROM leads WHERE id=?", (lid,))
    elif op in ("done", "undo"):
        x("UPDATE leads SET done=? WHERE id=?", (1 if op == "done" else 0, lid))
    return back("/admin/leads", "Готово")


@app.get("/health")
def health():
    return {"status": "alive"}
