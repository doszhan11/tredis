# Learning platform (tradeacademy.world)

Closed learning platform for traders: streams, video lessons and articles, comments, analytics, a device and region log per account, a watermark over the video, and the public TREDIS landing page at `/tredis`.

One FastAPI app, server-rendered HTML, SQLite. No build step.

## Files

| File | What it is |
| --- | --- |
| `main.py` | The whole app: auth and roles, streams, lessons, video streaming, admin pages, security log, analytics, landing route |
| `landing.html` | TREDIS landing page served at `/tredis` (the chart on it is generated in `main.py`) |
| `static/` | Logo and favicons |
| `requirements.txt`, `Procfile`, `railway.json`, `.python-version` | Railway build and start (Python 3.12, uvicorn) |

## Roles

- **Owner** (one): makes admins, sees all analytics, edits the rules text, sees landing leads.
- **Admin**: creates student accounts and picks their streams, creates streams and lessons, blocks or deletes accounts, resets passwords.
- **Student**: sees only the lessons of their own streams and comments on them.

## Run locally

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
DATA_DIR=./data OWNER_LOGIN=admin OWNER_PASSWORD=<at least 8 characters> DELETE_CODE=<code> \
  .venv/bin/uvicorn main:app --port 8000
```

The owner account is created on first start from `OWNER_LOGIN` and `OWNER_PASSWORD`. Without `OWNER_PASSWORD` the site shows a setup page.

## Variables

| Name | Meaning |
| --- | --- |
| `DATA_DIR` | Where the database and videos live (`/data` on Railway) |
| `OWNER_LOGIN`, `OWNER_PASSWORD` | Owner account, used only when it does not exist yet |
| `DELETE_CODE` | Code an admin types to delete a stream or an account. If it is not set, deleting is off |
| `SITE_NAME` | Name in the header and the tab title |
| `MAX_UPLOAD_MB` | Largest video upload (default 1500) |

Never commit their values.

## Deploy

Railway: project `trading-academy`, service `web`, volume `web-data` mounted at `/data`, domains `tradeacademy.world` and `www.tradeacademy.world`.

The service is deployed from a local folder, not from this repository:

```bash
railway up -p d76b36ca-f18f-4c85-af41-3cb0a0d95242 -s e26c8c45-9f68-4aac-9479-6a73a8607fd7 -e fbe44f69-0ddd-4c06-8fd6-451449edd0e3 --detach
```

## Data

The SQLite database and lesson videos are students' data. They live only on the Railway volume and must never be committed (`data/` is ignored).

## Public TREDIS site

`/tredis` (RU), `/tredis/kz`, `/tredis/en` and the pages `/about`, `/project`, `/gallery`, `/news`, `/contacts`, `/card` under each language. Texts live in `site_content.py`, pages are rendered by `tredis_site.py`, images and deck PDFs in `static/site/`.

Optional variables for the site: `YM_ID` (Yandex Metrika counter), `YOUTUBE_ID` (startup video), `CONTACT_TG`, `CONTACT_EMAIL`, `CONTACT_PHONE`, `CONTACT_ADDRESS`, `SOCIAL_INSTAGRAM`, `SOCIAL_TIKTOK`, `SOCIAL_TELEGRAM`, `SOCIAL_YOUTUBE` (full https links). Empty ones are not shown.
