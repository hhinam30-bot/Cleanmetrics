"""CleanMetrics — Privacy-first, cookie-free web analytics in 1 line of script.

Flask + SQLite (WAL) + Gunicorn. No cookies, no localStorage, no personal data,
no third-party services and no paid APIs: it runs on Render's free tier at $0.

Run locally:   python app.py
On Render:     gunicorn app:app --workers 1 --threads 8 --timeout 60
"""

from __future__ import annotations

import os
import random
import re
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone

from flask import Flask, abort, g, jsonify, render_template, request

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

KST = timezone(timedelta(hours=9))
DAY = 86400
DEMO_SITE_ID = "demo"
SITE_ID_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
SITE_ID_RE = re.compile(r"^[a-z0-9]{4,16}$")
EMAIL_RE = re.compile(r"^[^@\s<>\"']+@[^@\s<>\"']+\.[A-Za-z]{2,}$")
DOMAIN_RE = re.compile(
    r"^(?=.{4,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$"
)
WAITLIST_PLANS = ("starter", "business")
LEGAL_UPDATED = "December 30, 2026"

# ------------------------------------------------------------------ legal pages
OPERATOR_NAME = "CleanMetrics (operated by YOUNG AI Studio, South Korea)"
SUPPORT_EMAIL = "hhinam30@gmail.com"
_MAIL = f'<a href="mailto:{SUPPORT_EMAIL}">{SUPPORT_EMAIL}</a>'

LEGAL_PAGES = {
    "terms": {
        "nav_label": "Terms",
        "title": "Terms of Service — CleanMetrics",
        "meta_description": "Terms of Service for CleanMetrics, a privacy-first, cookie-free web analytics service.",
        "h1": "Terms of Service",
        "intro": (
            "These Terms of Service govern your use of CleanMetrics, a privacy-first, cookie-free web "
            "analytics service available at this website. By creating a site or otherwise using "
            "CleanMetrics, you agree to these terms."
        ),
        "sections": [
            {
                "h": "1. The Service",
                "p": [
                    "CleanMetrics provides lightweight, cookie-free website traffic analytics: a one-line "
                    "tracking script, an anonymous collection endpoint and a real-time dashboard. A Free plan "
                    "is available at no cost. Paid plans — Starter and Business — are offered when announced "
                    "on the pricing section of this website."
                ],
            },
            {
                "h": "2. Plans and payment",
                "p": [
                    "The Free plan is available at no cost and requires no account or payment details.",
                    "Paid plans are Starter ($9 per month) and Business ($29 per month), billed in US dollars. "
                    "During Early Access, paid plans can be joined through the waitlist on our pricing section; "
                    "no payment is taken until a paid plan is activated.",
                    "When paid plans launch, the order process is conducted by our online reseller Paddle.com. "
                    "Paddle.com is the Merchant of Record for all our orders and handles customer service "
                    "inquiries and returns. Paddle's own buyer terms and privacy policy also apply to your "
                    "purchase.",
                    "Paid subscriptions are auto-renewing and can be cancelled at any time; cancellation stops "
                    "future renewals and paid features remain available until the end of the period already paid for.",
                ],
            },
            {
                "h": "3. Acceptable use",
                "p": ["You agree not to use the Service to:"],
                "ul": [
                    "install the tracking script on sites you do not own or administer, or on sites that are unlawful, abusive, deceptive or infringing;",
                    "submit personal information (such as names, email addresses or IP addresses) through the collection API;",
                    "attempt to disrupt, overload, probe or gain unauthorized access to the Service or its systems;",
                    "impersonate another person or organization, or misrepresent your affiliation with one.",
                ],
            },
            {
                "h": "4. Your data and privacy",
                "p": [
                    "CleanMetrics is designed to measure traffic without tracking people. The tracking script "
                    "sets no cookies, reads or writes no localStorage, and the collection API stores only the "
                    "page path, the referring host, a coarse device class derived from screen width, and a "
                    "timestamp.",
                    "You are responsible for letting visitors know about analytics on your website as required "
                    "by the laws that apply to you.",
                ],
            },
            {
                "h": "5. Site data and availability",
                "p": [
                    "Free-site data is stored on our hosting infrastructure and may be reset or cleared when "
                    "the server restarts, is redeployed or after a period of inactivity. Do not rely on "
                    "CleanMetrics as a permanent archive of analytics data."
                ],
            },
            {
                "h": "6. No warranty and limitation of liability",
                "p": [
                    'The Service is provided "as is" and "as available", without warranties of any kind, '
                    "express or implied, to the extent permitted by law.",
                    f"To the extent permitted by law, {OPERATOR_NAME} is not liable for any indirect, "
                    "incidental or consequential damages — for example, lost traffic data, missed visits or "
                    "business decisions made from the statistics — arising from your use of the Service or "
                    "from your inability to use it.",
                    "Nothing in these terms limits any liability that cannot be limited under applicable law.",
                ],
            },
            {
                "h": "7. Changes and termination",
                "p": [
                    "We may modify, suspend or discontinue features of the Service at any time, and we may "
                    "remove content or sites that violate these terms or the law. If a paid feature is "
                    "discontinued during a period you have already paid for, our Refund Policy applies."
                ],
            },
            {
                "h": "8. Governing law",
                "p": [
                    "These terms are governed by the laws of the Republic of Korea, without regard to conflict "
                    "of law rules. Any dispute arising from these terms or the Service will be subject to the "
                    "courts of the Republic of Korea."
                ],
            },
            {
                "h": "9. Contact",
                "p": [
                    f"CleanMetrics is operated by YOUNG AI Studio, South Korea. Questions about these terms "
                    f"can be sent to {_MAIL}. See also our Privacy Policy and Refund Policy."
                ],
            },
        ],
    },
    "privacy": {
        "nav_label": "Privacy",
        "title": "Privacy Policy — CleanMetrics",
        "meta_description": "How CleanMetrics collects, uses and protects information — cookie-free anonymous analytics, Early Access waitlist emails and server logs.",
        "h1": "Privacy Policy",
        "intro": (
            "This Privacy Policy explains what information CleanMetrics collects when you use this "
            "website, how we use it and the choices you have. CleanMetrics is operated by YOUNG AI Studio, "
            "South Korea."
        ),
        "sections": [
            {
                "h": "1. What we collect",
                "p": ["We collect only the information needed to run the Service:"],
                "ul": [
                    "<b>Anonymous pageviews (for site owners):</b> the site ID, the page path, the referring host "
                    "(for example <code>google.com</code> or <code>Direct</code>), a device class "
                    "(Desktop or Mobile) derived from screen width, and a timestamp. We do not store the IP "
                    "address, a full referrer URL, a user ID or any cookie with a pageview.",
                    "<b>Site registrations:</b> the domain name you register and the site ID issued for it.",
                    "<b>Early Access waitlist:</b> your email address and the plan you selected (Starter or Business).",
                    "<b>Server logs:</b> standard access logs (such as IP address, browser type and time of "
                    "request) kept by our hosting provider for security and diagnostics.",
                ],
            },
            {
                "h": "2. How we use information",
                "p": ["We use this information to:"],
                "ul": [
                    "aggregate anonymous pageviews into the dashboard for each registered site;",
                    "notify waitlist members when paid plans launch;",
                    "keep the Service secure, prevent abuse and diagnose technical problems.",
                ],
            },
            {
                "h": "3. What we do not do",
                "p": [
                    "The CleanMetrics tracking script sets no cookies and does not use localStorage, "
                    "sessionStorage, fingerprinting or cross-site identifiers. We do not use third-party "
                    "analytics, advertising or tracking cookies, and we do not sell or rent personal "
                    "information. The Service loads no external CDN or third-party scripts."
                ],
            },
            {
                "h": "4. Cookies and local storage",
                "p": [
                    "CleanMetrics sets no cookies on visitor devices. Because no cookies are used and the data "
                    "is aggregated anonymously, our analytics are designed to work without cookie consent "
                    "banners under the GDPR and similar laws. Hosting-provider logs may be kept for security."
                ],
            },
            {
                "h": "5. Service providers",
                "p": ["We share information only with the providers that help us run the Service:"],
                "ul": [
                    "<b>Render</b> (hosting, United States) — hosts the Service and its server logs;",
                    "<b>Paddle.com</b> — once paid plans launch, Paddle acts as Merchant of Record and processes "
                    "payment and billing data under its own privacy policy. CleanMetrics does not receive or "
                    "store your full card details.",
                ],
            },
            {
                "h": "6. Retention and deletion",
                "p": [
                    "Pageviews and sites are kept while the Service runs and may be cleared when the server "
                    "restarts, is redeployed or after a period of inactivity.",
                    "Waitlist email addresses are kept until paid plans have launched and the waitlist has been "
                    "notified, or until you ask us to delete your entry.",
                    f"You can ask us to delete your site, its pageviews or your email address at any time by "
                    f"emailing {_MAIL}. We aim to respond within 30 days.",
                ],
            },
            {
                "h": "7. Your rights",
                "p": [
                    "Depending on where you live, you may have the right to access, correct, delete or object "
                    f"to the processing of your personal information. To exercise any of these rights, contact us at {_MAIL}."
                ],
            },
            {
                "h": "8. Children",
                "p": [
                    "The Service is not directed to children under 13 (or the minimum age required in your "
                    f"country). If you believe a child has submitted personal information, contact us at {_MAIL} "
                    "and we will delete it."
                ],
            },
            {
                "h": "9. International transfers",
                "p": [
                    "Your information may be processed in countries other than your own, including the United "
                    "States, where our hosting provider (Render) is located. We take reasonable steps to "
                    "protect information wherever it is processed."
                ],
            },
            {
                "h": "10. Changes to this policy",
                "p": [
                    'We may update this Privacy Policy from time to time. The "Last updated" date at the top '
                    "of this page shows when it was last revised, and material changes will be posted on this page."
                ],
            },
            {
                "h": "11. Contact",
                "p": [
                    f"CleanMetrics is operated by YOUNG AI Studio, South Korea. For any privacy question or "
                    f"request, email {_MAIL}."
                ],
            },
        ],
    },
    "refund": {
        "nav_label": "Refund",
        "title": "Refund Policy — CleanMetrics",
        "meta_description": "CleanMetrics' 30-day money-back guarantee and refund process for the Starter and Business plans.",
        "h1": "Refund Policy",
        "intro": (
            "We want you to be satisfied with CleanMetrics. This Refund Policy explains how refunds work "
            "for paid plans."
        ),
        "sections": [
            {
                "h": "1. 30-day money-back guarantee",
                "p": [
                    f"If you are not satisfied with a paid plan, you may request a full refund within 30 days of "
                    f"purchase. Email {_MAIL} or contact Paddle's buyer support, and we will arrange the refund."
                ],
            },
            {
                "h": "2. How refunds are processed",
                "p": [
                    "Payments for CleanMetrics are handled by Paddle.com as our online reseller and Merchant of "
                    "Record. Paddle handles returns and issues the refund to your original payment method.",
                    "Once approved, refunds usually appear on your statement within 5–10 business days, "
                    "depending on your bank or card issuer. Any currency conversion difference is set by your card issuer.",
                ],
            },
            {
                "h": "3. Subscriptions (Starter and Business)",
                "p": [
                    "Starter ($9 per month) and Business ($29 per month) are auto-renewing subscriptions. You "
                    "can cancel at any time; cancellation stops future renewals and your paid features remain "
                    "available until the end of the period you have already paid for.",
                    "Refunds for subscription renewals follow the same 30-day money-back guarantee: request a "
                    "refund within 30 days of the renewal charge.",
                ],
            },
            {
                "h": "4. How to request a refund",
                "p": [
                    f"Email {_MAIL} with the email address you used at checkout and, if you have it, your "
                    "Paddle order or receipt number. We aim to respond within 2 business days."
                ],
            },
            {
                "h": "5. Complaints",
                "p": [
                    f"If you have a complaint about a purchase or a refund, email {_MAIL}. We aim to respond "
                    "within 2 business days and will work with Paddle to resolve the issue."
                ],
            },
            {
                "h": "6. Contact",
                "p": [
                    f"CleanMetrics is operated by YOUNG AI Studio, South Korea. Questions about this policy can "
                    f"be sent to {_MAIL}."
                ],
            },
        ],
    },
}

LEGAL_ORDER = ("terms", "privacy", "refund")
LEGAL_LABELS = {
    "terms": "Terms of Service",
    "privacy": "Privacy Policy",
    "refund": "Refund Policy",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS sites (
  id TEXT PRIMARY KEY,
  domain TEXT NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS pageviews (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  site_id TEXT NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
  path TEXT NOT NULL,
  referrer TEXT NOT NULL DEFAULT 'Direct',
  device TEXT NOT NULL DEFAULT 'Desktop',
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pv_site_time ON pageviews(site_id, created_at);
CREATE INDEX IF NOT EXISTS idx_pv_site_path ON pageviews(site_id, path);
CREATE TABLE IF NOT EXISTS waitlist (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL UNIQUE,
  plan TEXT NOT NULL,
  created_at INTEGER NOT NULL
);
"""

# 1-line tracker. No cookies, no localStorage, no fingerprints: page path,
# referrer, screen width only. ~500 bytes.
CM_JS = r"""(function(){
  var s=document.currentScript;if(!s)return;
  var id=s.getAttribute("data-site");if(!id)return;
  var d={site:id,path:location.pathname||"/",ref:document.referrer||"",w:window.screen?screen.width:0};
  var u=s.src.replace(/\/cm\.js(\?.*)?$/,"/api/collect");
  var b=JSON.stringify(d);
  if(navigator.sendBeacon){
    navigator.sendBeacon(u,new Blob([b],{type:"text/plain;charset=UTF-8"}));
  }else{
    var x=new XMLHttpRequest();x.open("POST",u,true);
    x.setRequestHeader("Content-Type","text/plain;charset=UTF-8");x.send(b);
  }
})();
"""


def now_s() -> int:
    return int(time.time())


def kst_midnight(ts: int) -> int:
    dt = datetime.fromtimestamp(ts, KST)
    return int(dt.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())


def normalize_domain(raw) -> str | None:
    if not isinstance(raw, str):
        return None
    s = raw.strip().lower()
    if not s or len(s) > 300:
        return None
    if "://" in s:
        s = s.split("://", 1)[1]
    s = re.split(r"[/?#]", s, 1)[0]
    if "@" in s:
        s = s.rsplit("@", 1)[1]
    s = s.split(":", 1)[0].strip(".")
    if s.startswith("www."):
        s = s[4:]
    if not DOMAIN_RE.match(s):
        return None
    return s


def clean_path(raw) -> str:
    p = raw if isinstance(raw, str) else "/"
    p = p.split("#", 1)[0].split("?", 1)[0].strip()
    p = re.sub(r"[\x00-\x1f\x7f]", "", p)
    if not p.startswith("/"):
        p = "/" + p
    return p[:200] or "/"


def referrer_host(raw) -> str:
    if not isinstance(raw, str):
        return "Direct"
    r = raw.strip()
    if not r:
        return "Direct"
    m = re.match(r"^[a-z][a-z0-9+.-]*://([^/?#]+)", r, re.I) or re.match(
        r"^([^/?#]+)", r
    )
    host = m.group(1) if m else ""
    host = host.rsplit("@", 1)[-1].split(":", 1)[0].strip(".").lower()
    if host.startswith("www."):
        host = host[4:]
    if not host or not re.match(r"^[a-z0-9.-]{1,100}$", host):
        return "Direct"
    return host


def device_for_width(raw) -> str:
    try:
        w = int(float(raw))
    except (TypeError, ValueError):
        return "Desktop"
    return "Mobile" if 0 < w <= 768 else "Desktop"


def _connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def _new_site_id(conn: sqlite3.Connection) -> str:
    for _ in range(50):
        sid = "".join(secrets.choice(SITE_ID_ALPHABET) for _ in range(8))
        if conn.execute("SELECT 1 FROM sites WHERE id=?", (sid,)).fetchone() is None:
            return sid
    raise RuntimeError("Could not allocate a site id")


DEMO_PATHS = [
    ("/", 40),
    ("/pricing", 17),
    ("/blog/cookie-free-analytics", 14),
    ("/features", 12),
    ("/docs/install", 10),
    ("/about", 7),
]
DEMO_REFS = [
    ("Direct", 38),
    ("google.com", 29),
    ("news.ycombinator.com", 11),
    ("twitter.com", 8),
    ("linkedin.com", 6),
    ("reddit.com", 5),
    ("bing.com", 3),
]
DEMO_DESKTOP_WIDTHS = [1280, 1366, 1440, 1536, 1920]
DEMO_MOBILE_WIDTHS = [360, 375, 390, 414, 430]


def seed_demo(conn: sqlite3.Connection, now: int | None = None) -> None:
    """Create the public /demo site with 14 days of believable sample traffic."""
    now = int(now if now is not None else now_s())
    if conn.execute("SELECT 1 FROM sites WHERE id=?", (DEMO_SITE_ID,)).fetchone() is None:
        conn.execute(
            "INSERT INTO sites (id, domain, created_at) VALUES (?,?,?)",
            (DEMO_SITE_ID, "demo.cleanmetrics.app", now - 13 * DAY),
        )
    if (
        conn.execute(
            "SELECT COUNT(*) AS c FROM pageviews WHERE site_id=?", (DEMO_SITE_ID,)
        ).fetchone()["c"]
        > 0
    ):
        conn.commit()
        return

    rnd = random.Random(20261230)
    today_start = kst_midnight(now)
    # Oldest -> today target daily pageviews (a steady, believable ramp).
    targets = [41, 47, 52, 49, 61, 68, 64, 76, 85, 81, 93, 108, 121, 136]
    paths = [p for p, _ in DEMO_PATHS]
    path_w = [w for _, w in DEMO_PATHS]
    refs = [r for r, _ in DEMO_REFS]
    ref_w = [w for _, w in DEMO_REFS]
    rows = []
    for i, target in enumerate(targets):
        day_start = today_start - (13 - i) * DAY
        if i == 13:
            elapsed = max(60, now - today_start)
            count = max(9, int(target * min(1.0, elapsed / DAY)))
            span = elapsed
        else:
            count = max(1, int(round(target * rnd.uniform(0.9, 1.1))))
            span = DAY
        for _ in range(count):
            ts = day_start + rnd.randrange(0, max(1, span))
            if ts > now:
                ts = now
            device = "Mobile" if rnd.random() < 0.42 else "Desktop"
            width = rnd.choice(
                DEMO_MOBILE_WIDTHS if device == "Mobile" else DEMO_DESKTOP_WIDTHS
            )
            rows.append(
                (
                    DEMO_SITE_ID,
                    rnd.choices(paths, weights=path_w, k=1)[0],
                    rnd.choices(refs, weights=ref_w, k=1)[0],
                    device_for_width(width),
                    ts,
                )
            )
    conn.executemany(
        "INSERT INTO pageviews (site_id, path, referrer, device, created_at) VALUES (?,?,?,?,?)",
        rows,
    )
    conn.commit()


def snippet_for(site_id: str, base: str) -> str:
    return f'<script defer src="{base}/cm.js" data-site="{site_id}"></script>'


def site_stats(conn: sqlite3.Connection, site_id: str, now: int | None = None) -> dict:
    now = int(now if now is not None else now_s())
    today_start = kst_midnight(now)
    out = conn.execute(
        "SELECT COALESCE(SUM(CASE WHEN created_at>=? THEN 1 ELSE 0 END),0) AS today,"
        " COALESCE(SUM(CASE WHEN created_at>=? THEN 1 ELSE 0 END),0) AS last7,"
        " COALESCE(SUM(CASE WHEN created_at>=? THEN 1 ELSE 0 END),0) AS last30,"
        " COUNT(*) AS total FROM pageviews WHERE site_id=?",
        (today_start, today_start - 6 * DAY, today_start - 29 * DAY, site_id),
    ).fetchone()

    start = today_start - 13 * DAY
    per_day = {
        r["d"]: r["c"]
        for r in conn.execute(
            "SELECT strftime('%Y-%m-%d', created_at, 'unixepoch', '+9 hours') AS d,"
            " COUNT(*) AS c FROM pageviews WHERE site_id=? AND created_at>=? GROUP BY d",
            (site_id, start),
        )
    }
    days = []
    for i in range(13, -1, -1):
        ts = today_start - i * DAY
        dt = datetime.fromtimestamp(ts, KST)
        key = dt.strftime("%Y-%m-%d")
        days.append(
            {
                "date": key,
                "label": f"{dt.month}/{dt.day}",
                "count": int(per_day.get(key, 0)),
            }
        )

    total = int(out["total"])

    def shares(rows, key):
        return [
            {
                key: r["k"],
                "count": int(r["c"]),
                "share": round((r["c"] / total * 100) if total else 0, 1),
            }
            for r in rows
        ]

    pages = conn.execute(
        "SELECT path AS k, COUNT(*) AS c FROM pageviews WHERE site_id=? "
        "GROUP BY path ORDER BY c DESC, path ASC LIMIT 6",
        (site_id,),
    ).fetchall()
    refs = conn.execute(
        "SELECT referrer AS k, COUNT(*) AS c FROM pageviews WHERE site_id=? "
        "GROUP BY referrer ORDER BY c DESC, referrer ASC LIMIT 6",
        (site_id,),
    ).fetchall()
    devs = conn.execute(
        "SELECT device AS k, COUNT(*) AS c FROM pageviews WHERE site_id=? "
        "GROUP BY device ORDER BY c DESC",
        (site_id,),
    ).fetchall()
    device_rows = {r["k"]: int(r["c"]) for r in devs}
    devices = [
        {
            "name": name,
            "count": device_rows.get(name, 0),
            "share": round(device_rows.get(name, 0) / total * 100, 1) if total else 0,
        }
        for name in ("Desktop", "Mobile")
    ]

    return {
        "total": total,
        "today": int(out["today"]),
        "last7": int(out["last7"]),
        "last30": int(out["last30"]),
        "avg14": round(sum(d["count"] for d in days) / 14, 1),
        "days": days,
        "top_pages": shares(pages, "path"),
        "referrers": shares(refs, "name"),
        "devices": devices,
    }


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.update(
        DB_PATH=os.environ.get(
            "CLEANMETRICS_DB", os.path.join(BASE_DIR, "data", "cleanmetrics.db")
        ),
        MAX_CONTENT_LENGTH=16 * 1024,
        SEED_DEMO=True,
    )
    if config:
        app.config.update(config)

    db_path = app.config["DB_PATH"]
    if db_path != ":memory:":
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    with closing(_connect(db_path)) as conn:
        conn.executescript(SCHEMA)
        if app.config.get("SEED_DEMO"):
            seed_demo(conn)
        conn.commit()

    def db() -> sqlite3.Connection:
        if "db" not in g:
            g.db = _connect(db_path)
        return g.db

    @app.teardown_appcontext
    def close_db(_exc):
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    def base_url() -> str:
        return request.url_root.rstrip("/")

    def legal_links():
        return [
            (s, LEGAL_PAGES[s]["nav_label"], LEGAL_LABELS[s]) for s in LEGAL_ORDER
        ]

    # ---------------------------------------------------------------- landing
    @app.get("/")
    def index():
        base = base_url()
        return render_template(
            "index.html",
            base_url=base + "/",
            canonical_url=base + "/",
            snippet_placeholder=snippet_for("YOURSITE", base),
            waitlist_count=db()
            .execute("SELECT COUNT(*) AS c FROM waitlist")
            .fetchone()["c"],
        )

    # ---------------------------------------------------------------- sites
    @app.post("/api/sites")
    def api_create_site():
        data = request.get_json(silent=True) or request.form
        domain = normalize_domain(data.get("domain"))
        if not domain:
            return (
                jsonify(
                    ok=False,
                    error="Enter a valid domain like yourwebsite.com",
                ),
                400,
            )
        conn = db()
        site_id = _new_site_id(conn)
        conn.execute(
            "INSERT INTO sites (id, domain, created_at) VALUES (?,?,?)",
            (site_id, domain, now_s()),
        )
        conn.commit()
        base = base_url()
        return (
            jsonify(
                ok=True,
                site_id=site_id,
                domain=domain,
                dashboard_url=f"/dashboard/{site_id}",
                script_url=f"{base}/cm.js",
                snippet=snippet_for(site_id, base),
            ),
            201,
        )

    # ---------------------------------------------------------------- tracker
    @app.get("/cm.js")
    def cm_js():
        res = app.response_class(CM_JS, mimetype="application/javascript")
        res.headers["Cache-Control"] = "public, max-age=3600"
        return res

    @app.post("/api/collect")
    def api_collect():
        data = request.get_json(silent=True)
        if data is None:
            raw = request.get_data(as_text=True) or ""
            if raw:
                try:
                    import json

                    data = json.loads(raw)
                except (ValueError, TypeError):
                    data = None
        if data is None and request.form:
            data = request.form
        if not isinstance(data, dict):
            return jsonify(ok=False, error="Invalid payload"), 400
        site_id = str(data.get("site") or "").strip()
        if not SITE_ID_RE.match(site_id):
            return jsonify(ok=False, error="Unknown site"), 404
        conn = db()
        if conn.execute("SELECT 1 FROM sites WHERE id=?", (site_id,)).fetchone() is None:
            return jsonify(ok=False, error="Unknown site"), 404
        path = clean_path(data.get("path"))
        ref = referrer_host(data.get("ref") or data.get("referrer"))
        device = device_for_width(data.get("w") if data.get("w") is not None else data.get("width"))
        cur = conn.execute(
            "INSERT INTO pageviews (site_id, path, referrer, device, created_at) VALUES (?,?,?,?,?)",
            (site_id, path, ref, device, now_s()),
        )
        conn.commit()
        return jsonify(ok=True, id=cur.lastrowid, path=path, referrer=ref, device=device)

    # ---------------------------------------------------------------- stats
    @app.get("/api/stats/<site_id>")
    def api_stats(site_id: str):
        conn = db()
        site = conn.execute("SELECT * FROM sites WHERE id=?", (site_id,)).fetchone()
        if site is None:
            return jsonify(ok=False, error="Unknown site"), 404
        stats = site_stats(conn, site_id)
        return jsonify(
            ok=True,
            site={"id": site["id"], "domain": site["domain"]},
            **stats,
        )

    # ---------------------------------------------------------------- dashboard
    @app.get("/dashboard/<site_id>")
    def dashboard(site_id: str):
        if not SITE_ID_RE.match(site_id or ""):
            abort(404)
        site = db().execute("SELECT * FROM sites WHERE id=?", (site_id,)).fetchone()
        if site is None:
            abort(404)
        return render_dashboard(site)

    @app.get("/demo")
    def demo():
        site = db().execute("SELECT * FROM sites WHERE id=?", (DEMO_SITE_ID,)).fetchone()
        if site is None:
            abort(404)
        return render_dashboard(site)

    def render_dashboard(site):
        base = base_url()
        return render_template(
            "dashboard.html",
            site=site,
            is_demo=site["id"] == DEMO_SITE_ID,
            snippet=snippet_for(site["id"], base),
            base_url=base + "/",
            canonical_url=f"{base}/dashboard/{site['id']}",
        )

    # ---------------------------------------------------------------- waitlist
    @app.post("/api/waitlist")
    def api_waitlist():
        data = request.get_json(silent=True) or request.form
        email = str(data.get("email") or "").strip().lower()
        plan = str(data.get("plan") or "starter").strip().lower()
        if plan not in WAITLIST_PLANS:
            plan = "starter"
        if not EMAIL_RE.match(email) or len(email) > 254:
            return jsonify(ok=False, error="Enter a valid email address"), 400
        conn = db()
        existing = conn.execute(
            "SELECT id, plan FROM waitlist WHERE email=?", (email,)
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE waitlist SET plan=? WHERE id=?", (plan, existing["id"])
            )
            conn.commit()
            wid, already = existing["id"], True
        else:
            cur = conn.execute(
                "INSERT INTO waitlist (email, plan, created_at) VALUES (?,?,?)",
                (email, plan, now_s()),
            )
            conn.commit()
            wid, already = cur.lastrowid, False
        count = conn.execute("SELECT COUNT(*) AS c FROM waitlist").fetchone()["c"]
        return (
            jsonify(
                ok=True,
                id=wid,
                email=email,
                plan=plan,
                already=already,
                count=count,
            ),
            200 if already else 201,
        )

    @app.get("/api/waitlist/count")
    def api_waitlist_count():
        count = db().execute("SELECT COUNT(*) AS c FROM waitlist").fetchone()["c"]
        return jsonify(ok=True, count=count)

    # ---------------------------------------------------------------- legal & ops
    def render_legal(slug: str):
        page = LEGAL_PAGES[slug]
        base = base_url()
        return render_template(
            "legal.html",
            page=page,
            legal_links=legal_links(),
            canonical_url=f"{base}/{slug}",
            base_url=base + "/",
            updated=LEGAL_UPDATED,
            support_email=SUPPORT_EMAIL,
        )

    @app.get("/terms")
    def terms_page():
        return render_legal("terms")

    @app.get("/privacy")
    def privacy_page():
        return render_legal("privacy")

    @app.get("/refund")
    def refund_page():
        return render_legal("refund")

    @app.get("/sitemap.xml")
    def sitemap_xml():
        base = base_url()
        urls = [
            (base + "/", "weekly", "1.0"),
            (base + "/demo", "daily", "0.8"),
        ]
        urls += [(f"{base}/{slug}", "yearly", "0.3") for slug in LEGAL_ORDER]
        xml = render_template("sitemap.xml", urls=urls, lastmod="2026-12-30")
        return app.response_class(xml, mimetype="application/xml")

    @app.get("/robots.txt")
    def robots_txt():
        base = base_url()
        body = (
            "User-agent: *\n"
            "Allow: /\n"
            "Disallow: /api/\n"
            "Disallow: /dashboard/\n"
            "\n"
            f"Sitemap: {base}/sitemap.xml\n"
        )
        return app.response_class(body, mimetype="text/plain")

    @app.get("/healthz")
    def healthz():
        return jsonify(ok=True, service="cleanmetrics")

    @app.errorhandler(404)
    def not_found(_e):
        if request.path.startswith("/api/"):
            return jsonify(ok=False, error="Not found"), 404
        base = base_url()
        return (
            render_template(
                "not_found.html",
                base_url=base + "/",
                legal_links=legal_links(),
            ),
            404,
        )

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
