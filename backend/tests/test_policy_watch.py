"""官方动态监测：用假抓取器验证基线、新通知、页面变化和失败记录。"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from app import policy_watch as pw

REPO = Path(__file__).resolve().parents[2]

RSS = """<?xml version="1.0"?><rss><channel>
<item><title>{title}</title><link>{link}</link><pubDate>Mon, 30 Nov 2026 10:00:00 +0000</pubDate></item>
</channel></rss>"""

TBS = """<html><body><ul>
<li><a href="/announcements/public-notice-to-importers">Public notice to importers</a></li>
<li><a href="/about">About</a></li>{extra}</ul></body></html>"""


def _root(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "policy_watch").mkdir(parents=True)
    (root / "content_seed" / "entries").mkdir(parents=True)
    shutil.copy(REPO / "content_seed" / "entries" / "tanzania-pvoc-building-materials.json",
                root / "content_seed" / "entries")
    config = {
        "listings": [
            {"id": "son", "country": "NG", "agency": "SON", "name": "SON", "url": "https://son.gov.ng/feed/",
             "homepage": "https://son.gov.ng/", "kind": "rss"},
            {"id": "tbs", "country": "TZ", "agency": "TBS", "name": "TBS", "url": "https://www.tbs.go.tz/announcements",
             "homepage": "https://www.tbs.go.tz/announcements", "kind": "html",
             "link_pattern": "tbs\\.go\\.tz/announcements/[a-z0-9-]+$"},
            {"id": "blocked", "country": "KE", "agency": "KEBS", "name": "KEBS", "url": "https://www.kebs.org/",
             "kind": "html", "link_pattern": "news"},
        ],
        "watch_domains": ["tbs.go.tz"],
    }
    (root / "policy_watch" / "sources.json").write_text(json.dumps(config), "utf-8")
    return root


def _fetcher(pages: dict[str, pw.FetchResult]):
    def fetch(url: str) -> pw.FetchResult:
        return pages.get(url, pw.FetchResult(ok=False, status=403, error="HTTP 403"))
    return fetch


def _html(body: str, url: str = "") -> pw.FetchResult:
    return pw.FetchResult(ok=True, status=200, body=body.encode(), content_type="text/html; charset=utf-8", final_url=url)


def _rss(title: str, link: str) -> pw.FetchResult:
    return pw.FetchResult(ok=True, status=200, body=RSS.format(title=title, link=link).encode(),
                          content_type="application/rss+xml")


def test_first_run_is_baseline_then_new_items_and_page_changes(tmp_path: Path) -> None:
    root = _root(tmp_path)
    tbs_url = "https://www.tbs.go.tz/announcements"
    watched = pw.collect_watch_pages(root, ["tbs.go.tz"])
    assert watched and all("tbs.go.tz" in p["url"] for p in watched)
    page_url = watched[0]["url"]

    pages = {
        "https://son.gov.ng/feed/": _rss("SONCAP notice", "https://son.gov.ng/a/"),
        tbs_url: _html(TBS.format(extra=""), tbs_url),
        page_url: _html("<p>Fee is USD 100</p><p>Visitors: 123</p>"),
    }
    feed, report = pw.run(root, fetch=_fetcher(pages), sleep=lambda _: None)
    assert not report.has_news  # 第一次只建基线
    assert all(i["baseline"] for i in feed["items"])
    tbs_items = [i for i in feed["items"] if i["sourceId"] == "tbs"]
    assert [i["title"] for i in tbs_items] == ["Public notice to importers"]  # /about 不匹配
    son = next(i for i in feed["items"] if i["sourceId"] == "son")
    assert son["publishedAt"] == "2026-11-30"
    blocked = next(s for s in feed["sources"] if s["id"] == "blocked")
    assert blocked["status"] == "failed" and blocked["error"] == "HTTP 403"

    # 第二次：TBS 出一条新公告，来源页正文变化；访客计数变化不算
    pages[tbs_url] = _html(TBS.format(extra='<li><a href="/announcements/revised-hs-codes">Revised HS codes</a></li>'), tbs_url)
    pages[page_url] = _html("<p>Fee is USD 150</p><p>Visitors: 999</p>")
    feed, report = pw.run(root, fetch=_fetcher(pages), sleep=lambda _: None)
    assert [i["title"] for i in report.new_items] == ["Revised HS codes"]
    assert not report.new_items[0]["baseline"]
    assert [p["url"] for p in report.changed_pages] == [page_url]
    assert "USD 150" in report.diffs[page_url]
    md = pw.render_report(feed, report)
    assert "Revised HS codes" in md and "tanzania-pvoc-building-materials" in md and "KEBS" in md

    # 第三次：TBS 被拦截，保留上次抓到的内容，不算变化
    del pages[tbs_url]
    pages[page_url] = _html("<p>Fee is USD 150</p><p>Visitors: 1000</p>")
    feed, report = pw.run(root, fetch=_fetcher(pages), sleep=lambda _: None)
    assert not report.has_news
    tbs = next(s for s in feed["sources"] if s["id"] == "tbs")
    assert tbs["status"] == "failed" and tbs["lastSuccessAt"]
    assert len([i for i in feed["items"] if i["sourceId"] == "tbs"]) == 2


def test_blocked_page_disguised_as_200_is_not_success(tmp_path: Path) -> None:
    root = _root(tmp_path)
    pages = {"https://son.gov.ng/feed/": _html("<html><body>Just a moment...</body></html>")}
    feed, _ = pw.run(root, fetch=_fetcher(pages), sleep=lambda _: None, write=False)
    son = next(s for s in feed["sources"] if s["id"] == "son")
    assert son["status"] == "failed" and son["error"]


def test_extra_pages_and_read_more_prefix() -> None:
    pages = pw.with_extra_pages(
        [], [{"url": "https://alfandegas.mef.gw/pauta-aduaneira/", "title": "Pauta Aduaneira", "countries": ["GW"]}]
    )
    assert pages[0]["entries"] == [] and pages[0]["countries"] == ["GW"]
    items = pw.extract_listing_html(
        '<a href="/noticias/fmi-aprova">Ler mais: FMI APROVA REVISÃO DO PROGRAMA</a>',
        "https://www.mef.gw/noticias",
        r"mef\.gw/noticias/[a-z0-9-]+$",
    )
    assert items[0]["title"] == "FMI APROVA REVISÃO DO PROGRAMA"
    assert pw.is_relevant("Nova pauta aduaneira para importação de cimento")
