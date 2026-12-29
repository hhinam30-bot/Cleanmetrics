# CleanMetrics — Privacy-first, cookie-free web analytics in 1 line of script

A Simple Analytics–style, global English MVP: Flask + SQLite + Gunicorn, **no cookies, no localStorage, no personal data, no third-party APIs**, $0 to run.

## Features

- **Landing page (`/`)** — English global copy, 1-click site registration (domain → `site_id` + 1-line snippet), live demo link, pricing (Free $0 / Starter $9/mo / Business $29/mo) with Early Access waitlist stored in SQLite, legal footer.
- **Tracker (`GET /cm.js`) & collector (`POST /api/collect`)** — a sub-1 KB deferred script using `navigator.sendBeacon`; stores only page path, referring host, device class (Desktop/Mobile from screen width) and timestamp. No IP, no cookie, no user ID.
- **Real-time dashboard (`/dashboard/<site_id>`, demo at `/demo`)** — total pageviews, today, last 7 days, avg/day, 14-day SVG chart, top pages, referrers, device split. Auto-refreshes every 5 seconds. **Send Test Pageview** button records a live pageview and shows the count rise immediately.
- **Ops & compliance routes** — `/healthz` (`{"ok": true}`), `/terms`, `/privacy`, `/refund`, `/sitemap.xml`, `/robots.txt`.

## Run locally

```bash
pip install -r requirements.txt
python app.py                      # http://127.0.0.1:5000
# or
gunicorn app:app --workers 1 --threads 8 --timeout 60
```

Environment: `CLEANMETRICS_DB` (SQLite path; default `data/cleanmetrics.db`), `PORT`.

## Test

```bash
python -m pytest -q
```

## Install snippet (issued on registration)

```html
<script defer src="https://YOUR-HOST/cm.js" data-site="SITE_ID"></script>
```

## Deploy on Render

1. Push this folder to a GitHub repository.
2. Render → New → Blueprint (uses `render.yaml`) or Web Service: build `pip install -r requirements.txt`, start `gunicorn app:app --workers 1 --threads 8 --timeout 60`.
3. Optional: attach a Render disk and set `CLEANMETRICS_DB=/var/data/cleanmetrics.db` so analytics survive deploys.

A YOUNG AI product.
