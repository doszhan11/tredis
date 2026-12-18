import os
import re
from urllib.parse import quote
from html import escape as e

from site_content import LANGS, LANG_NAMES, HTML_LANG, T
from site_segments import SEG, SEG_KEYS

BASE = os.path.dirname(os.path.abspath(__file__))
PAGES = ("about", "project", "gallery", "news", "contacts", "card", "traders", "students", "authors")

with open(os.path.join(BASE, "landing.html"), encoding="utf-8") as f:
    _src = f.read()
CSS = re.search(r"<style>(.*?)</style>", _src, re.S).group(1)

EXTRA_CSS = """
.menu{overflow-x:auto}.menu a{white-space:nowrap;padding:8px 9px}.hd{gap:16px}
.lang{display:flex;gap:2px;padding:3px;border:1px solid var(--line2);border-radius:10px}
.lang a{font-size:12px;font-weight:600;color:var(--mut);padding:5px 8px;border-radius:7px}
.lang a.on{background:rgba(92,182,255,.15);color:var(--blue)}
.menu a.on{color:var(--text);background:rgba(255,255,255,.06)}
.login{font-size:13px;color:var(--mut);white-space:nowrap}.login:hover{color:var(--text)}
.ph{padding:72px 0 40px}.ph h1{font-size:clamp(34px,4.6vw,52px);margin:0}
.ph .lead{margin-top:14px}
.seg{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:44px}
.seg .card ul{margin:14px 0 0;padding-left:18px;color:var(--mut);font-size:14px}.seg .card li{margin:4px 0}
.seg .who{font-size:12px;font-weight:600;letter-spacing:.1em;text-transform:uppercase;color:var(--gold)}
.prod.three{grid-template-columns:repeat(3,1fr)}.pc.c3{background:radial-gradient(120% 90% at 100% 0%,rgba(38,194,129,.18),transparent 55%),linear-gradient(180deg,#0d1612,#0a0e0c)}.pc.c3 h3{color:var(--green)}
.pc h3{font-size:26px}.pc .date{position:static;align-self:flex-start;margin-bottom:14px}
.team{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:34px}
.team .card img{width:100%;aspect-ratio:5/6;object-fit:cover;border-radius:14px;margin-bottom:16px}
.team .role{color:var(--blue);font-size:14px;font-weight:600}
.nums{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-top:30px}
.nums .card b{display:block;font-family:Montserrat,sans-serif;font-size:32px;letter-spacing:-.02em}
.gal{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:34px}
.gal figure{margin:0;background:var(--card);border:1px solid var(--line);border-radius:18px;overflow:hidden}
.gal img{width:100%;height:260px;object-fit:cover;object-position:top;background:#0a0e15}
.gal figcaption{padding:14px 16px;font-size:14px;color:var(--mut)}
.news{display:grid;gap:14px;margin-top:34px;max-width:860px}
.news article{display:grid;grid-template-columns:140px 1fr;gap:20px;padding:22px 24px;border:1px solid var(--line);border-radius:16px;background:var(--card)}
.news time{font-family:Montserrat,sans-serif;font-weight:700;color:var(--blue);font-size:15px}
.news h3{font-size:19px;margin:0 0 6px}.news p{margin:0;color:var(--mut)}
.cgrid{display:grid;grid-template-columns:1fr 1.2fr;gap:24px;margin-top:34px}
.citem{display:flex;justify-content:space-between;gap:16px;padding:16px 18px;border:1px solid var(--line);border-radius:14px;background:var(--card);margin-bottom:12px}
.citem span{color:var(--mut)}.citem a{color:var(--blue)}
.map{width:100%;height:100%;min-height:340px;border:0;border-radius:18px;filter:grayscale(.2)}
.video{position:relative;padding-top:56.25%;border-radius:18px;overflow:hidden;border:1px solid var(--line2);margin-top:24px}
.video iframe,.video video{position:absolute;inset:0;width:100%;height:100%;border:0}
.decks{display:flex;gap:12px;flex-wrap:wrap;margin-top:20px}
.tvl{margin-top:22px;align-self:flex-start}
.shots{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:34px}
.shots figure{margin:0;background:var(--card);border:1px solid var(--line);border-radius:18px;overflow:hidden}
.shots figure:first-child{grid-column:1/-1}.shots img{width:100%;display:block;object-fit:cover;object-position:top}
.shots figure:first-child img{height:auto}.shots figure:not(:first-child) img{height:220px}
.shots figcaption{padding:14px 16px;font-size:14px;color:var(--mut)}
.plans{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:34px}
.plan{position:relative;display:flex;flex-direction:column;padding:30px 26px;border:1px solid var(--line2);border-radius:22px;background:var(--card)}
.plan.hl{border-color:rgba(92,182,255,.6);background:radial-gradient(90% 70% at 50% 0%,rgba(47,124,246,.18),transparent 70%),var(--card)}
.plan .badge{position:absolute;top:18px;right:18px;font-size:12px;font-weight:600;color:#07090d;background:var(--blue);padding:4px 10px;border-radius:999px}
.plan h3{margin:0;font-size:22px}.plan .price{font-family:Montserrat,sans-serif;font-size:34px;font-weight:800;margin:14px 0 4px}
.plan .price small{font-size:15px;color:var(--mut);font-weight:600}.plan ul{margin:16px 0 24px;padding-left:18px;color:var(--mut);flex:1}.plan li{margin:7px 0}
.bots{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:30px}
.bot{display:flex;flex-direction:column;gap:6px;padding:24px;border:1px solid var(--line);border-radius:18px;background:var(--card)}
.bot b{font-size:18px}.bot .at{color:var(--blue);font-weight:600}.bot p{margin:0 0 12px;color:var(--mut)}
.steps{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-top:22px}
.steps div{padding:18px 20px;border:1px dashed var(--line2);border-radius:14px;color:var(--mut)}.steps b{color:var(--blue);margin-right:8px}
.idea{display:grid;grid-template-columns:repeat(2,1fr);gap:14px;margin-top:24px}
.loginb{border:1px solid var(--line2);border-radius:10px;padding:9px 14px;color:var(--text)!important;font-weight:600;font-size:14px;white-space:nowrap}
.loginb:hover{background:rgba(255,255,255,.06)}
@media (max-width:980px){.shots,.plans,.bots,.steps,.idea{grid-template-columns:1fr}.shots figure:first-child{grid-column:auto}}
.bcard{max-width:420px;margin:30px auto 0;padding:34px;border-radius:24px;border:1px solid var(--line2);text-align:center;
background:radial-gradient(90% 120% at 0% 0%,rgba(47,124,246,.18),transparent 55%),radial-gradient(70% 90% at 100% 100%,rgba(227,183,90,.12),transparent 60%),var(--card)}
.bcard img.qr{width:200px;height:200px;margin:22px auto 10px;border-radius:12px;background:#fff;padding:8px}
.bcard h2{font-size:26px;max-width:none}.bcard .links{display:grid;gap:8px;margin-top:18px}
@media (max-width:980px){
  .menu{display:flex;order:3;width:100%;margin:0}.hd{flex-wrap:wrap;height:auto;padding:10px 20px;gap:10px}
  .seg,.prod.three,.team,.gal,.nums,.cgrid{grid-template-columns:1fr}.news article{grid-template-columns:1fr;gap:6px}
}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-top:10px}
.stats div{padding:22px;border:1px solid var(--line);border-radius:16px;background:var(--card)}
.stats b{display:block;font-family:Montserrat,sans-serif;font-size:34px;color:var(--blue)}.stats span{color:var(--mut);font-size:14px}
.story{display:grid;grid-template-columns:1.1fr 1fr;gap:34px;align-items:start;margin-top:24px}
.story p{color:var(--mut);font-size:17px;line-height:1.7;margin:0 0 14px}
.story figure{margin:0;border:1px solid var(--line);border-radius:18px;overflow:hidden;background:var(--card)}.story img{width:100%;display:block}
.story figcaption{padding:12px 16px;font-size:13px;color:var(--mut)}
.team .card ul{margin:12px 0 0;padding-left:18px;color:var(--mut);font-size:14px}.team .card li{margin:4px 0}
.jour{position:relative;display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-top:30px}
.jour:before{content:"";position:absolute;left:0;right:0;top:7px;height:2px;background:linear-gradient(90deg,var(--blue),var(--gold))}
.jour div{position:relative;padding-top:34px}.jour div:before{content:"";position:absolute;top:0;left:0;width:16px;height:16px;border-radius:50%;background:#07090d;border:3px solid var(--blue);box-sizing:border-box}
.jour b{display:block;color:var(--blue);font-family:Montserrat,sans-serif;margin-bottom:6px}.jour p{margin:0;color:var(--mut);font-size:15px}
.ctab{margin-top:70px;padding:40px;border-radius:24px;border:1px solid var(--line2);display:flex;justify-content:space-between;align-items:center;gap:24px;flex-wrap:wrap;
background:radial-gradient(80% 140% at 0% 0%,rgba(47,124,246,.2),transparent 60%),radial-gradient(60% 120% at 100% 100%,rgba(227,183,90,.12),transparent 60%),var(--card)}
.ctab h2{margin:0;font-size:30px}.ctab p{margin:8px 0 0;color:var(--mut)}.ctab .btns{display:flex;gap:12px;flex-wrap:wrap}
.mkt{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-top:26px}
.mkt div{padding:26px;border:1px solid var(--line);border-radius:18px;background:var(--card)}.mkt div:last-child{border-color:rgba(92,182,255,.55)}
.mkt i{font-style:normal;font-size:13px;font-weight:700;letter-spacing:.12em;color:var(--gold)}.mkt b{display:block;font-family:Montserrat,sans-serif;font-size:34px;margin:6px 0}.mkt p{margin:0;color:var(--mut);font-size:14px}
.bmx{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:16px}.bmx div{display:flex;justify-content:space-between;padding:16px 20px;border:1px dashed var(--line2);border-radius:14px;color:var(--mut)}.bmx b{color:var(--text)}
.r4{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-top:26px}.r4 div{padding:22px;border:1px solid var(--line);border-radius:16px;background:var(--card)}
.r4 b{color:var(--blue);font-family:Montserrat,sans-serif}.r4 p{margin:8px 0 0;color:var(--mut);font-size:15px}
.dk{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-top:22px}
.dk div{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:18px 20px;border:1px solid var(--line);border-radius:14px;background:var(--card)}
.dk b{font-size:15px}.dk a{color:var(--blue);font-size:14px;font-weight:600;margin-left:12px}
.gsg{display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-top:22px}.gsl b{display:block;margin-bottom:-8px}
.shots.s3 figure:first-child{grid-column:auto}.shots.s3 img,.shots.s3 figure:first-child img{height:300px;object-fit:cover;object-position:top}
.sm{color:var(--mut);font-size:13px;margin-top:12px}
@media (max-width:980px){.gsg,.stats,.story,.jour,.mkt,.bmx,.r4,.dk{grid-template-columns:1fr}.jour:before{display:none}}
"""


def env(name):
    return os.environ.get(name, "").strip()


def metrika():
    ym = env("YM_ID")
    if not ym.isdigit():
        return ""
    return (f'<script>(function(m,e,t,r,i,k,a){{m[i]=m[i]||function(){{(m[i].a=m[i].a||[]).push(arguments)}};m[i].l=1*new Date();'
            f'for(var j=0;j<document.scripts.length;j++){{if(document.scripts[j].src===r){{return;}}}}'
            f'k=e.createElement(t),a=e.getElementsByTagName(t)[0],k.async=1,k.src=r,a.parentNode.insertBefore(k,a)}})'
            f'(window,document,"script","https://mc.yandex.ru/metrika/tag.js","ym");'
            f'ym({ym},"init",{{clickmap:true,trackLinks:true,accurateTrackBounce:true,webvisor:true}});</script>'
            f'<noscript><div><img src="https://mc.yandex.ru/watch/{ym}" style="position:absolute;left:-9999px" alt=""></div></noscript>')


def tg_user():
    return env("CONTACT_TG").lstrip("@") or "fosldo"


def tg_link(text=""):
    return f"https://t.me/{tg_user()}" + (f"?text={quote(text)}" if text else "")


def url(lang, page="home"):
    return f"/tredis/{lang}" + ("" if page == "home" else f"/{page}")


LOGO = ('<svg width="30" height="30" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="8" fill="#101722"/>'
        '<path d="M9 8v16M16 6v20M23 9v13" stroke="#5cb6ff" stroke-width="2" stroke-linecap="round"/><rect x="7" y="12" width="4" height="7" rx="1" fill="#ef5350"/>'
        '<rect x="14" y="10" width="4" height="10" rx="1" fill="#26c281"/><rect x="21" y="11" width="4" height="6" rx="1" fill="#26c281"/></svg>')

FAVICON = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%23080b11'/%3E"
           "%3Cpath d='M9 8v16M16 6v20M23 9v13' stroke='%235cb6ff' stroke-width='2' stroke-linecap='round'/%3E%3Crect x='7' y='12' width='4' height='7' rx='1' fill='%23ef5350'/%3E"
           "%3Crect x='14' y='10' width='4' height='10' rx='1' fill='%2326c281'/%3E%3Crect x='21' y='11' width='4' height='6' rx='1' fill='%2326c281'/%3E%3C/svg%3E")

SCRIPT = """<script>(function(){var q=new URLSearchParams(location.search);var ok=document.getElementById('ok'),er=document.getElementById('er');
if(ok&&q.get('sent')==='1')ok.classList.add('on');if(er&&q.get('sent')==='0')er.classList.add('on');
if('IntersectionObserver' in window){var io=new IntersectionObserver(function(es){es.forEach(function(x){if(x.isIntersecting){x.target.classList.add('in');io.unobserve(x.target)}})},{threshold:.12});
document.querySelectorAll('.rv').forEach(function(el,i){el.style.transitionDelay=(i%5)*70+'ms';io.observe(el)});}else document.querySelectorAll('.rv').forEach(function(el){el.classList.add('in')});})();</script>"""


def shell(lang, page, title, body):
    t = T[lang]
    nav = "".join(f'<a href="{url(lang, p)}"{" class=on" if p == page else ""}>{t["nav"][p]}</a>' for p in ("home", "about", "project", "gallery", "news", "contacts"))
    langs = "".join(f'<a href="{url(l, page)}"{" class=on" if l == lang else ""} hreflang="{HTML_LANG[l]}">{LANG_NAMES[l]}</a>' for l in LANGS)
    alts = "".join(f'<link rel="alternate" hreflang="{HTML_LANG[l]}" href="https://tradeacademy.world{url(l, page)}">' for l in LANGS)
    full = title if page == "home" else f"{title} · TREDIS"
    return f"""<!doctype html><html lang="{HTML_LANG[lang]}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(full)}</title><meta name="description" content="{e(t['desc'])}"><meta name="theme-color" content="#07090d">
<meta property="og:title" content="{e(full)}"><meta property="og:description" content="{e(t['desc'])}"><meta property="og:type" content="website">
<meta property="og:image" content="https://tradeacademy.world/tredis/img/alert.jpg">{alts}
<link rel="icon" type="image/svg+xml" href="{FAVICON}">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Montserrat:wght@600;700;800&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
<style>{CSS}{EXTRA_CSS}</style>{metrika()}</head><body>
<header><div class="wrap hd"><a class="logo" href="{url(lang)}" aria-label="TREDIS">{LOGO}TREDIS</a>
<nav class="menu">{nav}</nav><div class="lang">{langs}</div><a class="loginb" href="/login">{t['login']}</a>
<a class="btn pri" href="{url(lang)}#contact"><span class="full">{t['apply']}</span><span class="short">{t['apply_short']}</span></a></div></header>
<main id="top">{body}</main>
<footer><div class="wrap"><div class="ft"><a class="logo" href="{url(lang)}" style="font-size:16px">TREDIS</a>
<span>{" · ".join(f'<a href="{url(lang, k)}">{e(SEG[lang][k]["nav"])}</a>' for k in SEG_KEYS)} · <a href="{url(lang, 'contacts')}">{t['nav']['contacts']}</a> · <a href="{url(lang, 'card')}">{t['card_h']}</a> · © 2026 TREDIS · tradeacademy.world</span></div>
<p class="disc">{e(t['disc'])}</p></div></footer>{SCRIPT}</body></html>"""


GSLIDES = {
    "TREDIS_PitchDeck_KZ": "1WSH1ZxAtI5DAKtytuzH0f61-q7BBUBHR2KALbGGN-eo",
    "TREDIS_PitchDeck_RU": "1kJPz61RUK9yP4BfzbVsM_e7pEzt39SKrr50SWTDIqTw",
    "TREDIS_PitchDeck_EN": "1M9_Tbrq1Rb_b2kDqQC9YhHuRKIBVam77Ic08JFSVTXs",
    "TREDIS_SalesDeck_KZ": "11CafEpMXMvS6P9e-cxMv56zQOw-X_0dRRffywxO0kBo",
    "TREDIS_SalesDeck_RU": "1qGigzW-jeypRdkMwCkOnZX4LZ0iMkqF8zh5p3Gh2ock",
    "TREDIS_SalesDeck_EN": "13Vb8BE6nsvN_7pCLcouJN5qXLw81Ijgn_gEtEXGq4ZI",
}
GS_URL = "https://docs.google.com/presentation/d/{}/"
DECK_V = "20261217"


def head(t, key_h, key_lead=None):
    lead = f'<p class="lead">{e(t[key_lead])}</p>' if key_lead else ""
    return f'<section class="ph"><div class="wrap"><h1>{e(t[key_h])}</h1>{lead}</div></section>'


def mark(v, t):
    return {"y": '<span class="y">✓</span>', "n": '<span class="n">✕</span>', "s": f'<span class="s">{e(t["soon"])}</span>'}[v]


def contact_form(lang, t):
    opts = "".join(f"<option>{e(r)}</option>" for r in t["roles"])
    needs = "".join(f'<div class="need"><i>{i}</i>{e(n)}</div>' for i, n in enumerate(t["needs"], 1))
    return f"""<section class="sec" id="contact"><div class="wrap"><div class="cbox"><div>
<div class="eyebrow">{e(t['c_eye'])}</div><h2 style="font-size:clamp(26px,3.4vw,36px)">{e(t['c_h'])}</h2>
<p class="lead" style="font-size:16px">{e(t['c_lead'])}</p><div class="needs">{needs}</div></div>
<form method="post" action="/tredis/lead"><input type="hidden" name="lang" value="{lang}">
<div class="done" id="ok">{e(t['ok'])}</div><div class="done ferr" id="er">{e(t['err'])}</div>
<div class="two"><div class="f"><label for="n">{e(t['f_name'])}</label><input id="n" name="name" required maxlength="80" placeholder="{e(t['f_name_ph'])}"></div>
<div class="f"><label for="c">{e(t['f_contact'])}</label><input id="c" name="contact" required maxlength="80" placeholder="@username / +7…"></div></div>
<div class="f"><label for="r">{e(t['f_role'])}</label><select id="r" name="role">{opts}</select></div>
<div class="f"><label for="m">{e(t['f_msg'])} <span style="color:var(--mut);font-weight:500">({e(t['f_opt'])})</span></label><textarea id="m" name="message" maxlength="1500" placeholder="{e(t['f_msg_ph'])}"></textarea></div>
<div class="hp" aria-hidden="true"><label>Website<input name="website" tabindex="-1" autocomplete="off"></label></div>
<button class="btn pri" style="width:100%">{e(t['f_send'])}</button><p class="fnote">{e(t['f_note'])}</p></form></div></div></section>"""


def home(lang, chart):
    t = T[lang]
    trust = "".join(f"<div><b>{e(a)}</b>{e(b)}</div>" for a, b in t["trust"])
    segs = "".join(f'<div class="card rv" style="display:flex;flex-direction:column"><span class="who">0{i}</span><h3>{e(h)}</h3><p>{e(p)}</p><ul style="flex:1">{"".join(f"<li>{e(x)}</li>" for x in li)}</ul>'
                   f'<a class="btn ghost" style="margin-top:18px;align-self:flex-start" href="{url(lang, SEG_KEYS[i - 1])}">{e(SEG[lang]["_ui"]["more"])} →</a></div>'
                   for i, (h, p, li) in enumerate(t["segs"], 1))
    icons = ['<div class="ic r">⏱</div>', '<div class="ic">&lt;/&gt;</div>', '<div class="ic g">⧉</div>']
    probs = "".join(f'<div class="card rv">{icons[i]}<h3>{e(h)}</h3><p>{e(p)}</p></div>' for i, (h, p) in enumerate(t["probs"]))
    flow = "".join(f'<div class="st rv"><h3>{e(h)}</h3><p>{e(p)}</p><span class="tag {"now" if live else "soon"}">{e(t["now"] if live else t["soon"])}</span></div>'
                   for h, p, live in t["flow"])
    cls = ["b", "a", "c3"]
    prods = "".join(f'<div class="pc {cls[i]} rv"><span class="date">{e(d)}</span><span class="k">TradingView</span><h3>{e(n)}</h3><p>{e(p)}</p>'
                    f'<ul>{"".join(f"<li>{e(x)}</li>" for x in li)}</ul><a class="btn ghost tvl" href="{e(u)}" target="_blank" rel="noopener">{e(t["tv"])} ↗</a></div>'
                    for i, (d, n, p, li, u) in enumerate(t["prods"]))
    feats = "".join(f'<div class="feat"><b>{e(a)}</b><span>{e(b)}</span></div>' for a, b in t["feats"])
    ths = "".join(f'<th{" class=us" if i == 1 else ""}>{e(c)}</th>' for i, c in enumerate(t["cmp_cols"]))
    rows = "".join(f'<tr><td>{e(r[0])}</td><td class="us">{mark(r[1], t)}</td>' + "".join(f"<td>{mark(v, t)}</td>" for v in r[2:]) + "</tr>" for r in t["cmp_rows"])
    live = "".join(f'<figure class="rv"><a href="/tredis/img/{f}" target="_blank"><img src="/tredis/img/{f}" alt="{e(c)}" loading="lazy"></a><figcaption>{e(c)}</figcaption></figure>' for f, c in t["live"])
    plans = "".join(f'<div class="plan rv{" hl" if hl else ""}">{f'<span class="badge">{e(t["popular"])}</span>' if hl else ""}<h3>{e(n)}</h3>'
                    f'<div class="price">{e(pr)} <small>{e(t["month"])}</small></div><ul>{"".join(f"<li>{e(x)}</li>" for x in li)}</ul>'
                    f'<a class="btn {"pri" if hl else "ghost"}" href="{e(tg_link(t["buy_msg"].format(plan=n)))}" target="_blank" rel="noopener">{e(t["buy"])} · Telegram</a></div>'
                    for n, pr, li, hl in t["plans"])
    bots = "".join(f'<div class="bot rv"><b>{e(h)}</b><span class="at">@{e(u)}</span><p>{e(p)}</p>'
                   f'<a class="btn ghost" style="align-self:flex-start" href="https://t.me/{e(u)}" target="_blank" rel="noopener">{e(t["open_bot"])} ↗</a></div>' for u, h, p in t["bots"])
    steps = "".join(f"<div><b>{i}</b>{e(x)}</div>" for i, x in enumerate(t["steps"], 1))
    road = "".join(f'<div class="rs rv"><span class="n">{i}</span><h3>{e(h)}</h3><p>{e(p)}</p></div>' for i, (h, p) in enumerate(t["road"], 1))
    body = f"""<section class="sec hero"><div class="wrap hg"><div>
<span class="pill"><b>NEW</b> {e(t['pill'])}</span><h1>{t['h1']}</h1><p class="lead">{e(t['lead'])}</p>
<div class="cta"><a class="btn pri" href="#contact">{e(t['apply'])}</a><a class="btn ghost" href="#plans">{e(t['plans_eye'])}</a></div>
<div class="trust">{trust}</div></div>
<div class="term rv"><div class="term-top"><span class="dots"><i></i><i></i><i></i></span><span class="sym">{e(t['chart_cap'])}</span><span>{e(t['chart_sig'])}</span><span class="tf">15m</span></div>
{chart}<div class="term-foot"><div>{e(t['f_sig'])}<b style="color:var(--green)">BUY</b></div><div>{e(t['f_zone'])}<b style="color:var(--gold)">MAX block</b></div><div>{e(t['f_alert'])}<b>{e(t['f_on'])}</b></div></div></div></div></section>
<section class="sec" id="live"><div class="wrap"><div class="eyebrow">{e(t['live_eye'])}</div><h2 class="rv">{e(t['live_h'])}</h2><div class="shots">{live}</div></div></section>
<section class="sec" id="segments"><div class="wrap"><div class="eyebrow">{e(t['seg_eye'])}</div><h2 class="rv">{e(t['seg_h'])}</h2><div class="seg">{segs}</div></div></section>
<section class="sec" id="problems"><div class="wrap"><div class="eyebrow">{e(t['prob_eye'])}</div><h2 class="rv">{e(t['prob_h'])}</h2><div class="grid3">{probs}</div></div></section>
<section class="sec" id="features"><div class="wrap"><div class="eyebrow">{e(t['sol_eye'])}</div><h2 class="rv">{e(t['sol_h'])}</h2><p class="lead rv">{e(t['sol_lead'])}</p><div class="flow">{flow}</div></div></section>
<section class="sec" id="indicators"><div class="wrap"><div class="eyebrow">{e(t['prod_eye'])}</div><h2 class="rv">{e(t['prod_h'])}</h2><div class="prod three">{prods}</div>
<div class="prot rv"><div><div class="ic gr">✓</div><h3 style="margin-top:16px">{e(t['prot_h'])}</h3><p>{e(t['prot_p'])}</p></div><div class="feats">{feats}</div></div></div></section>
<section class="sec" id="plans"><div class="wrap"><div class="eyebrow">{e(t['plans_eye'])}</div><h2 class="rv">{e(t['plans_h'])}</h2><p class="lead rv">{e(t['plans_lead'])}</p><div class="plans">{plans}</div></div></section>
<section class="sec" id="telegram"><div class="wrap"><div class="eyebrow">{e(t['tg_eye'])}</div><h2 class="rv">{e(t['tg_h'])}</h2><p class="lead rv">{e(t['tg_lead'])}</p>
<div class="bots">{bots}</div><div class="steps">{steps}</div><a class="btn pri" style="margin-top:22px" href="{e(tg_link())}" target="_blank" rel="noopener">{e(t['tg_btn'])} · @{e(tg_user())}</a></div></section>
<section class="sec" id="compare"><div class="wrap"><div class="eyebrow">{e(t['cmp_eye'])}</div><h2 class="rv">{e(t['cmp_h'])}</h2>
<div class="tw rv"><table><thead><tr>{ths}</tr></thead><tbody>{rows}</tbody></table></div></div></section>
<section class="sec" id="roadmap"><div class="wrap"><div class="eyebrow">{e(t['road_eye'])}</div><h2 class="rv">{e(t['road_h'])}</h2><div class="road">{road}</div></div></section>
{contact_form(lang, t)}"""
    return shell(lang, "home", t["title"], body)


def cta_band(lang, t):
    return (f'<div class="ctab rv"><div><h2>{e(t["cta_h"])}</h2><p>{e(t["cta_p"])}</p></div><div class="btns">'
            f'<a class="btn pri" href="{e(tg_link())}" target="_blank" rel="noopener">Telegram · @{e(tg_user())}</a>'
            f'<a class="btn ghost" href="{url(lang, "contacts")}">{e(t["contacts_btn"])}</a></div></div>')


def about(lang):
    t = T[lang]
    stats = "".join(f"<div class=rv><b>{e(a)}</b><span>{e(b)}</span></div>" for a, b in t["stats"])
    story = "".join(f"<p>{e(x)}</p>" for x in t["story"])
    team = "".join(f'<div class="card rv"><img src="/tredis/img/{k}.jpg" alt="{e(n)}" loading="lazy"><h3 style="margin:0">{e(n)}</h3>'
                   f'<div class="role">{e(r)}</div><p style="margin-top:8px">{e(d)}</p>'
                   f'<ul>{"".join(f"<li>{e(x)}</li>" for x in t["team_more"].get(k, []))}</ul></div>' for k, n, r, d in t["team"])
    jour = "".join(f"<div class=rv><b>{e(a)}</b><p>{e(b)}</p></div>" for a, b in t["journey"])
    vals = "".join(f'<div class="card rv"><h3 style="margin-top:0">{e(h)}</h3><p>{e(p)}</p></div>' for h, p in t["values"])
    body = (head(t, "about_h", "about_lead") +
            f'<section class="sec" style="padding-top:10px"><div class="wrap"><div class="stats">{stats}</div>'
            f'<div class="eyebrow" style="margin-top:70px">{e(t["story_h"])}</div>'
            f'<div class="story"><div class="rv">{story}</div><figure class="rv"><img src="/tredis/img/lesson.jpg" alt="" loading="lazy">'
            f'<figcaption>{e(t["live"][2][1])}</figcaption></figure></div>'
            f'<div class="eyebrow" style="margin-top:70px">{e(t["mission_h"])}</div><h2 class="rv" style="max-width:900px">{e(t["mission"])}</h2>'
            f'<div class="eyebrow" style="margin-top:70px">{e(t["team_h"])}</div><div class="team">{team}</div>'
            f'<div class="eyebrow" style="margin-top:70px">{e(t["journey_h"])}</div><div class="jour">{jour}</div>'
            f'<div class="eyebrow" style="margin-top:70px">{e(t["values_h"])}</div><div class="idea">{vals}</div>'
            f'<div class="eyebrow" style="margin-top:70px">{e(t["where_h"])}</div><p class="lead rv">{e(t["where_p"])}</p>'
            f'{cta_band(lang, t)}</div></section>')
    return shell(lang, "about", t["nav"]["about"], body)


def project(lang):
    t = T[lang]
    nums = "".join(f'<div class="card rv"><b>{e(a)}</b><p>{e(b)}</p></div>' for a, b in t["nums"])
    steps = "".join(f'<div class="st rv"><h3>{e(h)}</h3><p>{e(p)}</p></div>' for h, p in t["how_steps"])
    idea = "".join(f'<div class="card rv"><h3 style="margin-top:0">{e(h)}</h3><p>{e(p)}</p></div>' for h, p in t["idea"])
    live = "".join(f'<figure class="rv"><a href="/tredis/img/{f}" target="_blank"><img src="/tredis/img/{f}" alt="{e(c)}" loading="lazy"></a><figcaption>{e(c)}</figcaption></figure>' for f, c in t["live"])
    cls = ["b", "a", "c3"]
    prods = "".join(f'<div class="pc {cls[i]} rv"><span class="date">{e(d)}</span><span class="k">TradingView</span><h3>{e(n)}</h3><p>{e(p)}</p>'
                    f'<ul>{"".join(f"<li>{e(x)}</li>" for x in li)}</ul><a class="btn ghost tvl" href="{e(u)}" target="_blank" rel="noopener">{e(t["tv"])} ↗</a></div>'
                    for i, (d, n, p, li, u) in enumerate(t["prods"]))
    plans = "".join(f'<div class="plan rv{" hl" if hl else ""}">{f'<span class="badge">{e(t["popular"])}</span>' if hl else ""}<h3>{e(n)}</h3>'
                    f'<div class="price">{e(pr)} <small>{e(t["month"])}</small></div><ul>{"".join(f"<li>{e(x)}</li>" for x in li)}</ul>'
                    f'<a class="btn {"pri" if hl else "ghost"}" href="{e(tg_link(t["buy_msg"].format(plan=n)))}" target="_blank" rel="noopener">{e(t["buy"])} · Telegram</a></div>'
                    for n, pr, li, hl in t["plans"])
    pbots = "".join(f'<div class="bot rv"><b>{e(h)}</b><span class="at">@{e(u)}</span><p>{e(p)}</p>'
                    f'<a class="btn pri" style="align-self:flex-start" href="https://t.me/{e(u)}" target="_blank" rel="noopener">{e(t["open_bot"])} ↗</a></div>' for u, h, p in t["bots"])
    psteps = "".join(f"<div><b>{i}</b>{e(x)}</div>" for i, x in enumerate(t["steps"], 1))
    bmx = "".join(f"<div><span>{e(a)}</span><b>{e(b)}</b></div>" for a, b in t["bm_extra"])
    mkt = "".join(f"<div class=rv><i>{e(a)}</i><b>{e(b)}</b><p>{e(c)}</p></div>" for a, b, c in t["market"])
    ths = "".join(f'<th{" class=us" if i == 1 else ""}>{e(c)}</th>' for i, c in enumerate(t["cmp_cols"]))
    rows = "".join(f'<tr><td>{e(r[0])}</td><td class="us">{mark(r[1], t)}</td>' + "".join(f"<td>{mark(v, t)}</td>" for v in r[2:]) + "</tr>" for r in t["cmp_rows"])
    r4 = "".join(f"<div class=rv><b>{e(a)}</b><p>{e(b)}</p></div>" for a, b in t["road4"])
    dk = "".join(f'<div><b>{e(lab)}</b><span><a href="{GS_URL.format(GSLIDES[f])}present" target="_blank" rel="noopener">Google Slides ↗</a>'
                 f'<a href="/tredis/img/{f}.pdf?v={DECK_V}" target="_blank">PDF</a><a href="/tredis/img/{f}.pptx?v={DECK_V}">PPTX</a></span></div>' for f, lab in t["decks"])
    L = lang.upper()
    emb = "".join(f'<div class="gsl rv"><b>{e(lab)}</b><div class="video"><iframe src="{GS_URL.format(GSLIDES[f])}embed?start=false&loop=false&delayms=5000" '
                  f'title="{e(lab)}" allowfullscreen loading="lazy"></iframe></div></div>' for f, lab in t["decks"] if f.endswith("_" + L))
    yt = env("YOUTUBE_ID")
    if re.fullmatch(r"[\w-]{6,20}", yt):
        player = (f'<iframe src="https://www.youtube-nocookie.com/embed/{e(yt)}" title="TREDIS" '
                  f'allow="accelerometer; encrypted-media; gyroscope; picture-in-picture" allowfullscreen loading="lazy"></iframe>')
    else:
        player = ('<video controls playsinline preload="metadata" poster="/tredis/img/promo-poster.jpg" '
                  'style="width:100%;height:100%;display:block;background:#000"><source src="/tredis/img/TREDIS_promo.mp4" type="video/mp4"></video>')
    video = f'<div class="eyebrow" style="margin-top:70px">{e(t["video_h"])}</div><div class="video rv">{player}</div>'
    sec = lambda key: f'<div class="eyebrow" style="margin-top:70px">{e(t[key])}</div>'
    body = (head(t, "proj_h", "proj_lead") +
            f'<section class="sec" style="padding-top:20px"><div class="wrap">{sec("idea_h")}<div class="idea">{idea}</div>{video}'
            f'{sec("live_eye")}<h2 class="rv">{e(t["live_h"])}</h2><div class="shots">{live}</div>'
            f'{sec("prod_h2")}<div class="prod three" style="margin-top:26px">{prods}</div>'
            f'{sec("tg_eye")}<h2 class="rv">{e(t["tg_h"])}</h2><p class="lead rv">{e(t["tg_lead"])}</p><div class="bots">{pbots}</div>'
            f'<div class="steps">{psteps}</div><div class="cta" style="margin-top:22px"><a class="btn pri" href="{e(tg_link(SEG[lang]["traders"]["tg_msg"]))}" target="_blank" rel="noopener">{e(t["tg_btn"])} · @{e(tg_user())}</a></div>'
            f'{sec("how_h")}<div class="flow" style="grid-template-columns:repeat(3,1fr)">{steps}</div>'
            f'{sec("nums_h")}<div class="nums">{nums}</div>'
            f'{sec("bm_h")}<div class="plans">{plans}</div><div class="bmx">{bmx}</div>'
            f'{sec("market_h")}<div class="mkt">{mkt}</div><p class="sm">{e(t["market_src"])}</p>'
            f'{sec("cmp_h2")}<div class="tw rv" style="margin-top:22px"><table><thead><tr>{ths}</tr></thead><tbody>{rows}</tbody></table></div>'
            f'{sec("road_h2")}<div class="r4">{r4}</div>'
            f'{sec("decks_h")}<p class="lead rv" style="font-size:16px">{e(t["decks_lead"])}</p><div class="gsg">{emb}</div><div class="dk">{dk}</div>'
            f'{cta_band(lang, t)}</div></section>')
    return shell(lang, "project", t["nav"]["project"], body)


def gallery(lang):
    t = T[lang]
    figs = "".join(f'<figure class="rv"><a href="/tredis/img/{f}" target="_blank"><img src="/tredis/img/{f}" alt="{e(c)}" loading="lazy"></a><figcaption>{e(c)}</figcaption></figure>'
                   for f, c in t["gal"])
    body = head(t, "gal_h", "gal_lead") + f'<section class="sec" style="padding-top:0"><div class="wrap"><div class="gal">{figs}</div></div></section>'
    return shell(lang, "gallery", t["nav"]["gallery"], body)


def news(lang):
    t = T[lang]
    posts = "".join(f'<article class="rv" id="n{i}"><time>{e(d)}</time><div><h3>{e(h)}</h3><p>{e(p)}</p></div></article>'
                    for i, (d, h, p) in enumerate(t["news"], 1))
    body = head(t, "news_h", "news_lead") + f'<section class="sec" style="padding-top:0"><div class="wrap"><div class="news">{posts}</div></div></section>'
    return shell(lang, "news", t["nav"]["news"], body)


def contact_items(t):
    items = []
    tg = env("CONTACT_TG").lstrip("@")
    if tg:
        items.append((t["c_tg"], f'<a href="https://t.me/{e(tg)}" target="_blank">@{e(tg)}</a>'))
    mail = env("CONTACT_EMAIL")
    if mail:
        items.append((t["c_mail"], f'<a href="mailto:{e(mail)}">{e(mail)}</a>'))
    ph = env("CONTACT_PHONE")
    if ph:
        items.append((t["c_phone"], f'<a href="tel:{e(re.sub(r"[^0-9+]", "", ph))}">{e(ph)}</a>'))
    for key, label in (("SOCIAL_INSTAGRAM", "Instagram"), ("SOCIAL_TIKTOK", "TikTok"), ("SOCIAL_TELEGRAM", "Telegram channel"), ("SOCIAL_YOUTUBE", "YouTube")):
        v = env(key)
        if v.startswith("https://"):
            items.append((label, f'<a href="{e(v)}" target="_blank">{e(v.split("://", 1)[1].rstrip("/"))}</a>'))
    return items


def contacts(lang):
    t = T[lang]
    rows = "".join(f'<div class="citem"><span>{e(a)}</span>{b}</div>' for a, b in contact_items(t))
    rows += f'<div class="citem"><span>{e(t["c_addr"])}</span>{e(env("CONTACT_ADDRESS") or t["addr"])}</div>'
    body = (head(t, "cont_h", "cont_lead") +
            f'<section class="sec" style="padding-top:0"><div class="wrap"><div class="cgrid"><div>{rows}'
            f'<a class="btn pri" href="{url(lang)}#contact" style="margin-top:8px">{e(t["c_form"])}</a></div>'
            f'<iframe class="map" loading="lazy" title="map" src="https://yandex.kz/map-widget/v1/?text={quote("Алматы, проспект Гагарина, 12")}&amp;z=16"></iframe>'
            f'</div></div></section>')
    return shell(lang, "contacts", t["nav"]["contacts"], body)


def card(lang):
    t = T[lang]
    name = t["team"][0][1]
    links = "".join(f'<div class="citem" style="margin:0"><span>{e(a)}</span>{b}</div>' for a, b in contact_items(t))
    body = (f'<section class="sec"><div class="wrap"><div class="bcard">{LOGO.replace("30", "56")}'
            f'<h2 style="margin-top:16px">{e(name)}</h2><div class="role" style="color:var(--blue);font-weight:600">{e(t["card_role"])}</div>'
            f'<img class="qr" src="/tredis/img/qr.svg" alt="QR"><p style="color:var(--mut);margin:0">{e(t["card_scan"])}</p>'
            f'<p style="margin:6px 0 0;font-weight:600">tradeacademy.world/tredis</p><div class="links">{links}</div>'
            f'<div class="cta" style="justify-content:center;margin-top:20px"><a class="btn pri" href="/tredis/img/TREDIS_Dosjan.vcf" download>vCard (.vcf)</a>'
            f'<a class="btn ghost" href="/tredis/img/TREDIS_vizitka.png" target="_blank">PNG</a><a class="btn ghost" href="/tredis/img/qr.png" target="_blank">QR</a></div></div></div></section>')
    return shell(lang, "card", t["card_h"], body)



def segment(lang, key):
    t, S = T[lang], SEG[lang]
    c, ui = S[key], S["_ui"]
    pains = "".join(f'<div class="card rv"><div class="ic r">✕</div><h3>{e(h)}</h3><p>{e(p)}</p></div>' for h, p in c["pains"])
    gets = "".join(f'<div class="card rv"><h3 style="margin-top:0">✓ {e(h)}</h3><p>{e(p)}</p></div>' for h, p in c["gets"])
    caps = {f: cp for f, cp in t["live"]}
    shots = "".join(f'<figure class="rv"><a href="/tredis/img/{f}" target="_blank"><img src="/tredis/img/{f}" alt="{e(caps.get(f, ""))}" loading="lazy"></a>'
                    f'<figcaption>{e(caps.get(f, ""))}</figcaption></figure>' for f in c["shots"])
    if c["plan"] is not None:
        plans = "".join(f'<div class="plan rv{" hl" if i == c["plan"] else ""}">{f'<span class="badge">{e(t["popular"])}</span>' if i == c["plan"] else ""}<h3>{e(n)}</h3>'
                        f'<div class="price">{e(pr)} <small>{e(t["month"])}</small></div><ul>{"".join(f"<li>{e(x)}</li>" for x in li)}</ul>'
                        f'<a class="btn {"pri" if i == c["plan"] else "ghost"}" href="{e(tg_link(t["buy_msg"].format(plan=n)))}" target="_blank" rel="noopener">{e(t["buy"])} · Telegram</a></div>'
                        for i, (n, pr, li, hl) in enumerate(t["plans"]))
        price = f'<section class="sec"><div class="wrap"><div class="eyebrow">{e(t["plans_eye"])}</div><h2 class="rv">{e(t["plans_h"])}</h2><p class="lead rv">{e(t["plans_lead"])}</p><div class="plans">{plans}</div></div></section>'
        steps = "".join(f"<div><b>{i}</b>{e(x)}</div>" for i, x in enumerate(t["steps"], 1))
        bots = "".join(f'<div class="bot rv"><b>{e(h)}</b><span class="at">@{e(u)}</span><p>{e(p)}</p>'
                       f'<a class="btn ghost" style="align-self:flex-start" href="https://t.me/{e(u)}" target="_blank" rel="noopener">{e(t["open_bot"])} ↗</a></div>' for u, h, p in t["bots"])
        join = (f'<section class="sec"><div class="wrap"><div class="eyebrow">{e(ui["steps_h"])}</div><h2 class="rv">{e(t["tg_h"])}</h2><p class="lead rv">{e(t["tg_lead"])}</p>'
                f'<div class="bots">{bots}</div><div class="steps">{steps}</div></div></section>')
    else:
        offer = "".join(f'<div class="rv"><i>{e(a)}</i><b style="font-size:26px">{e(b)}</b></div>' for a, b in c["offer"])
        price = (f'<section class="sec"><div class="wrap"><div class="eyebrow">{e(c["offer_h"])}</div><h2 class="rv">{e(c["offer_lead"])}</h2>'
                 f'<div class="mkt">{offer}</div></div></section>')
        join = ""
    faq = "".join(f'<div class="card rv"><h3 style="margin-top:0">{e(q)}</h3><p>{e(a)}</p></div>' for q, a in c["faq"])
    form = contact_form(lang, t)
    if key == "authors":
        r1 = e(t["roles"][1])
        form = form.replace(f"<option>{r1}</option>", f"<option selected>{r1}</option>")
    others = "".join(f'<a class="btn ghost" href="{url(lang, k)}">{e(S[k]["nav"])} →</a>' for k in SEG_KEYS if k != key)
    body = (f'<section class="sec hero" style="padding-bottom:30px"><div class="wrap"><span class="pill"><b>TREDIS</b> {e(c["eyebrow"])}</span>'
            f'<h1 style="max-width:980px">{e(c["h1"])}</h1><p class="lead">{e(c["lead"])}</p>'
            f'<div class="cta"><a class="btn pri" href="{e(tg_link(c["tg_msg"]))}" target="_blank" rel="noopener">{e(c["cta"])} · Telegram</a>'
            f'<a class="btn ghost" href="#contact">{e(t["apply"])}</a></div>'
            f'<div class="trust">{"".join(f"<div><b>{e(a)}</b>{e(b)}</div>" for a, b in t["trust"])}</div></div></section>'
            f'<section class="sec"><div class="wrap"><div class="eyebrow">{e(ui["pains_h"])}</div><div class="grid3">{pains}</div></div></section>'
            f'<section class="sec"><div class="wrap"><div class="eyebrow">{e(ui["gets_h"])}</div><div class="idea">{gets}</div></div></section>'
            f'<section class="sec"><div class="wrap"><div class="eyebrow">{e(ui["shots_h"])}</div><div class="shots s3">{shots}</div></div></section>'
            f'{price}{join}'
            f'<section class="sec"><div class="wrap"><div class="eyebrow">{e(ui["faq_h"])}</div><div class="grid3">{faq}</div>'
            f'<div class="eyebrow" style="margin-top:60px">{e(ui["other_h"])}</div><div class="decks">{others}</div></div></section>'
            f'{form}')
    return shell(lang, key, c["nav"], body)


RENDER = {"about": about, "project": project, "gallery": gallery, "news": news, "contacts": contacts, "card": card,
          "traders": lambda l: segment(l, "traders"), "students": lambda l: segment(l, "students"), "authors": lambda l: segment(l, "authors")}


def render(lang, page, chart):
    if lang not in LANGS:
        return None
    if page == "home":
        return home(lang, chart)
    fn = RENDER.get(page)
    return fn(lang) if fn else None
