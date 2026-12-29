"""CleanMetrics smoke tests — Flask test client, no browser, no network."""

import os
import sys
import tempfile

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

# Avoid creating work/cleanmetrics/data/cleanmetrics.db at import time.
os.environ.setdefault(
    "CLEANMETRICS_DB", os.path.join(tempfile.gettempdir(), "cleanmetrics-import-test.db")
)

from app import DEMO_SITE_ID, create_app  # noqa: E402


@pytest.fixture()
def app(tmp_path):
    return create_app({"DB_PATH": str(tmp_path / "cleanmetrics-test.db"), "TESTING": True})


@pytest.fixture()
def client(app):
    return app.test_client()


def register(client, domain="mywebsite.com"):
    res = client.post("/api/sites", json={"domain": domain})
    assert res.status_code == 201, res.get_data(as_text=True)
    data = res.get_json()
    assert data["ok"] is True
    return data


def collect(client, site_id, path="/", ref="", w=1440):
    res = client.post(
        "/api/collect", json={"site": site_id, "path": path, "ref": ref, "w": w}
    )
    assert res.status_code == 200, res.get_data(as_text=True)
    data = res.get_json()
    assert data["ok"] is True
    return data


def stats(client, site_id):
    res = client.get(f"/api/stats/{site_id}")
    assert res.status_code == 200
    return res.get_json()


# ------------------------------------------------------------------ landing
def test_landing_page_copy_pricing_and_links(client):
    res = client.get("/")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "Privacy-first, cookie-free web analytics in" in html
    assert "1 line of script" in html
    assert "GDPR compliant without annoying cookie banners" in html
    assert "/demo" in html
    assert "$0" in html and "$9" in html and "$29" in html
    assert 'id="waitlist-form"' in html
    assert "/terms" in html and "/privacy" in html and "/refund" in html


# ------------------------------------------------------------------ sites
def test_site_registration_normalizes_domain_and_returns_snippet(client):
    data = register(client, "https://www.Example.com/path?x=1")
    assert data["domain"] == "example.com"
    assert len(data["site_id"]) == 8
    assert data["dashboard_url"] == f"/dashboard/{data['site_id']}"
    snippet = data["snippet"]
    assert "<script defer" in snippet
    assert "/cm.js" in snippet
    assert f'data-site="{data["site_id"]}"' in snippet


def test_site_registration_rejects_invalid_domain(client):
    for bad in ("", "not a domain", "localhost", "http://", "foo", "a..b"):
        res = client.post("/api/sites", json={"domain": bad})
        assert res.status_code == 400, bad
        assert res.get_json()["ok"] is False


def test_two_sites_get_distinct_ids(client):
    a = register(client, "alpha.com")
    b = register(client, "beta.com")
    assert a["site_id"] != b["site_id"]


# ------------------------------------------------------------------ tracker
def test_cm_js_is_served_and_cookie_free(client):
    res = client.get("/cm.js")
    assert res.status_code == 200
    assert "javascript" in res.headers["Content-Type"]
    js = res.get_data(as_text=True)
    assert "data-site" in js
    assert "sendBeacon" in js
    assert "/api/collect" in js
    assert "document.cookie" not in js
    assert "localStorage" not in js
    assert "sessionStorage" not in js
    assert len(js.encode("utf-8")) < 1024


# ------------------------------------------------------------------ collect
def test_collect_stores_anonymous_pageview_and_device(client):
    site = register(client)
    sid = site["site_id"]

    r1 = collect(client, sid, path="/pricing?utm_source=x#top", ref="https://www.google.com/search?q=a", w=390)
    assert r1["path"] == "/pricing"
    assert r1["referrer"] == "google.com"
    assert r1["device"] == "Mobile"

    r2 = collect(client, sid, path="/", ref="", w=1440)
    assert r2["referrer"] == "Direct"
    assert r2["device"] == "Desktop"

    # text/plain beacon body (what navigator.sendBeacon sends from cm.js)
    res = client.post(
        "/api/collect",
        data='{"site":"%s","path":"/blog","ref":"https://news.ycombinator.com/item?id=1","w":1280}' % sid,
        content_type="text/plain;charset=UTF-8",
    )
    assert res.status_code == 200
    assert res.get_json()["device"] == "Desktop"

    st = stats(client, sid)
    assert st["total"] == 3
    assert st["today"] == 3
    assert st["days"][-1]["count"] == 3
    pages = {p["path"]: p["count"] for p in st["top_pages"]}
    assert pages["/pricing"] == 1 and pages["/blog"] == 1
    refs = {r["name"]: r["count"] for r in st["referrers"]}
    assert refs["google.com"] == 1 and refs["Direct"] == 1 and refs["news.ycombinator.com"] == 1
    devices = {d["name"]: d["count"] for d in st["devices"]}
    assert devices == {"Desktop": 2, "Mobile": 1}


def test_collect_rejects_unknown_or_invalid_site(client):
    res = client.post("/api/collect", json={"site": "doesnotexist", "path": "/"})
    assert res.status_code == 404
    res = client.post("/api/collect", json={"site": "", "path": "/"})
    assert res.status_code == 404
    res = client.post("/api/collect", json={"site": "../../etc", "path": "/"})
    assert res.status_code == 404
    res = client.post("/api/collect", data="not json", content_type="text/plain")
    assert res.status_code == 400


def test_collect_sanitizes_long_path(client):
    sid = register(client)["site_id"]
    r = collect(client, sid, path="/" + "a" * 500)
    assert len(r["path"]) == 200


# ------------------------------------------------------------------ dashboard
def test_dashboard_and_stats_reflect_collected_pageviews(client):
    site = register(client, "shop.example.org")
    sid = site["site_id"]

    res = client.get(f"/dashboard/{sid}")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "shop.example.org" in html
    assert "Send Test Pageview" in html
    assert f'data-site="{sid}"' not in html  # snippet is HTML-escaped in the page
    assert "cm.js" in html

    st0 = stats(client, sid)
    assert st0["total"] == 0
    assert len(st0["days"]) == 14

    for p in ("/", "/", "/pricing"):
        collect(client, sid, path=p, w=1440)
    st = stats(client, sid)
    assert st["total"] == 3
    assert st["today"] == 3
    assert st["last7"] == 3
    assert st["last30"] == 3
    assert st["days"][-1]["count"] == 3
    assert st["top_pages"][0] == {"path": "/", "count": 2, "share": 66.7}
    assert st["avg14"] == round(3 / 14, 1)


def test_dashboard_unknown_site_is_404(client):
    res = client.get("/dashboard/nosuchid")
    assert res.status_code == 404
    res = client.get("/api/stats/nosuchid")
    assert res.status_code == 404


# ------------------------------------------------------------------ demo
def test_demo_dashboard_has_seeded_sample_data(client):
    res = client.get("/demo")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "demo.cleanmetrics.app" in html
    assert "LIVE DEMO" in html
    assert "Send Test Pageview" in html

    st = stats(client, DEMO_SITE_ID)
    assert st["total"] > 500
    assert st["today"] > 0
    assert len(st["days"]) == 14
    assert all(d["count"] > 0 for d in st["days"][:-1])
    assert len(st["top_pages"]) >= 4
    assert len(st["referrers"]) >= 4
    assert sum(d["count"] for d in st["devices"]) == st["total"]
    assert sum(round(d["share"]) for d in st["devices"]) in (99, 100, 101)


def test_demo_live_count_increases_after_test_pageview(client):
    before = stats(client, DEMO_SITE_ID)["total"]
    collect(client, DEMO_SITE_ID, path="/pricing", ref="https://twitter.com/", w=390)
    after = stats(client, DEMO_SITE_ID)["total"]
    assert after == before + 1


# ------------------------------------------------------------------ waitlist
def test_waitlist_signup_duplicate_and_validation(client):
    res = client.post("/api/waitlist", json={"email": "Founder@Example.com", "plan": "starter"})
    assert res.status_code == 201
    d = res.get_json()
    assert d["ok"] is True and d["already"] is False and d["plan"] == "starter" and d["count"] == 1

    res = client.post("/api/waitlist", json={"email": "founder@example.com", "plan": "business"})
    assert res.status_code == 200
    d = res.get_json()
    assert d["already"] is True and d["plan"] == "business" and d["count"] == 1

    res = client.post("/api/waitlist", json={"email": "not-an-email", "plan": "starter"})
    assert res.status_code == 400
    assert res.get_json()["ok"] is False

    res = client.get("/api/waitlist/count")
    assert res.get_json()["count"] == 1

    # unknown plan falls back to starter
    res = client.post("/api/waitlist", json={"email": "second@example.com", "plan": "platinum"})
    assert res.status_code == 201
    assert res.get_json()["plan"] == "starter"
    assert res.get_json()["count"] == 2


# ------------------------------------------------------------------ legal & ops
@pytest.mark.parametrize(
    "path,needle",
    [
        ("/terms", "Terms of Service"),
        ("/privacy", "Privacy Policy"),
        ("/refund", "Refund Policy"),
    ],
)
def test_legal_pages(client, path, needle):
    res = client.get(path)
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert needle in html
    assert "YOUNG AI Studio" in html
    assert "/terms" in html and "/privacy" in html and "/refund" in html


def test_healthz(client):
    res = client.get("/healthz")
    assert res.status_code == 200
    assert res.get_json()["ok"] is True


def test_sitemap_and_robots(client):
    res = client.get("/sitemap.xml")
    assert res.status_code == 200
    assert "xml" in res.headers["Content-Type"]
    xml = res.get_data(as_text=True)
    assert "<urlset" in xml
    assert "/demo" in xml and "/terms" in xml and "/privacy" in xml and "/refund" in xml

    res = client.get("/robots.txt")
    assert res.status_code == 200
    txt = res.get_data(as_text=True)
    assert "Disallow: /api/" in txt
    assert "Sitemap:" in txt and "/sitemap.xml" in txt


def test_404_page(client):
    res = client.get("/does-not-exist")
    assert res.status_code == 404
    assert "404" in res.get_data(as_text=True)
