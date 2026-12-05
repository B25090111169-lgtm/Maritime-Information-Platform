"""官方动态监测：定时抓取各国监管机构的通知页，发现新通知和来源页变化。

只做“发现并提醒”，不改写任何条目，也不改核验日期：
- listings：各机构的公告/新闻列表页（RSS 或 HTML），新出现的链接记为新通知；
- pages：条目里引用的官方来源页，正文变了就记一次变化，文本快照存进
  policy_watch/snapshots/，变化前后可以在 git 历史和 Issue 里对照。

抓不到的站点如实记录失败原因，保留上一次成功抓到的内容，不编造。
只用标准库，单线程、每次请求间隔几秒，带通用浏览器 User-Agent。

用法（仓库根目录）：
    python -m app.policy_watch --root .. [--report report.md] [--dry-run]
在 backend 目录下运行时 --root 指向仓库根目录。
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import ssl
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urljoin, urldefrag, urlsplit
from xml.etree import ElementTree

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
TZ = timezone(timedelta(hours=8))  # 网站统一按北京时间记日期
MAX_ITEMS_PER_SOURCE = 30
MAX_BYTES = 8 * 1024 * 1024
REQUEST_GAP_SECONDS = 3.0
TIMEOUT_SECONDS = 45


# ---------------------------------------------------------------- fetching


@dataclass
class FetchResult:
    ok: bool
    status: int | None = None
    body: bytes = b""
    content_type: str = ""
    final_url: str = ""
    error: str = ""


Fetcher = Callable[[str], FetchResult]


def http_fetch(url: str) -> FetchResult:
    """抓一次；超时或连接被重置时再试一次。证书链不完整时补齐中间证书后重试（仍然校验证书）。"""
    result = _fetch_once(url, None)
    if not result.ok and result.error == "证书校验失败":  # 域名不符时补证书也没用
        context = _context_with_intermediate(url)
        if context is not None:
            result = _fetch_once(url, context)
    if not result.ok and result.error in {"连接超时", "连接被重置"}:
        time.sleep(REQUEST_GAP_SECONDS)
        result = _fetch_once(url, None)
    return result


def _fetch_once(url: str, context: ssl.SSLContext | None) -> FetchResult:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en;q=0.9",
            "Accept-Encoding": "gzip, deflate",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS, context=context) as response:
            raw = response.read(MAX_BYTES + 1)
            encoding = (response.headers.get("Content-Encoding") or "").lower()
            if encoding == "gzip":
                raw = gzip.decompress(raw)
            elif encoding == "deflate":
                raw = zlib.decompress(raw)
            return FetchResult(
                ok=True,
                status=response.status,
                body=raw[:MAX_BYTES],
                content_type=response.headers.get("Content-Type", ""),
                final_url=response.geturl(),
            )
    except urllib.error.HTTPError as exc:
        return FetchResult(ok=False, status=exc.code, error=f"HTTP {exc.code}")
    except urllib.error.URLError as exc:
        return FetchResult(ok=False, error=_short_error(exc.reason))
    except Exception as exc:  # noqa: BLE001 - 记录任何失败原因，不中断其他站点
        return FetchResult(ok=False, error=_short_error(exc))


def _context_with_intermediate(url: str) -> ssl.SSLContext | None:
    """不少政府网站漏配中间证书：浏览器会按证书里的 AIA 地址自动补齐，Python 不会。
    这里照浏览器的做法下载签发者证书，加进信任链后仍做完整校验。"""
    parts = urlsplit(url)
    host, port = parts.hostname, parts.port or 443
    if not host:
        return None
    try:
        leaf_pem = ssl.get_server_certificate((host, port), timeout=TIMEOUT_SECONDS)
        with tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False) as fh:
            fh.write(leaf_pem)
            leaf_path = fh.name
        try:
            decoded = ssl._ssl._test_decode_cert(leaf_path)  # type: ignore[attr-defined]
        finally:
            os.unlink(leaf_path)
        issuers = [u for u in decoded.get("caIssuers", ()) if u.startswith("http")]
        if not issuers:
            return None
        with urllib.request.urlopen(issuers[0], timeout=TIMEOUT_SECONDS) as response:
            der = response.read(1024 * 1024)
        pem = der.decode("ascii") if der.startswith(b"-----BEGIN") else ssl.DER_cert_to_PEM_cert(der)
        context = ssl.create_default_context()
        context.load_verify_locations(cadata=pem)
        return context
    except Exception:  # noqa: BLE001 - 补不上就按原来的证书错误记录
        return None


def _short_error(reason: object) -> str:
    text = str(reason) or reason.__class__.__name__
    if "Hostname mismatch" in text or "doesn't match" in text:
        return "证书校验失败（证书与域名不符，站点配置问题）"
    if "CERTIFICATE_VERIFY_FAILED" in text:
        return "证书校验失败"
    if "timed out" in text.lower():
        return "连接超时"
    if "Name or service not known" in text or "nodename nor servname" in text:
        return "域名解析失败"
    if "Connection refused" in text:
        return "连接被拒绝"
    if "Connection reset" in text:
        return "连接被重置"
    return text[:120]


def decode(body: bytes, content_type: str) -> str:
    match = re.search(r"charset=([\w-]+)", content_type, re.I)
    if not match:
        match = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", body[:4096], re.I)
    charset = match.group(1) if match else "utf-8"
    if isinstance(charset, bytes):
        charset = charset.decode("ascii", "ignore")
    try:
        return body.decode(charset, errors="replace")
    except LookupError:
        return body.decode("utf-8", errors="replace")


# ---------------------------------------------------------------- parsing

_SKIP_TAGS = {"script", "style", "noscript", "svg", "template", "iframe"}
_BLOCK_TAGS = {
    "p", "div", "li", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6",
    "br", "section", "article", "header", "footer", "table", "ul", "ol", "dt", "dd",
}


class _PageParser(HTMLParser):
    """收集链接（href + 文本）和正文文本行。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self.lines: list[str] = []
        self.title = ""
        self._skip = 0
        self._in_title = False
        self._href: str | None = None
        self._anchor_text: list[str] = []
        self._buffer: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP_TAGS:
            self._skip += 1
            return
        if tag == "title":
            self._in_title = True
        if tag in _BLOCK_TAGS:
            self._flush()
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._anchor_text = []

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_TAGS:
            self._skip = max(0, self._skip - 1)
            return
        if tag == "title":
            self._in_title = False
        if tag == "a" and self._href is not None:
            self.links.append((self._href, _clean(" ".join(self._anchor_text))))
            self._href = None
        if tag in _BLOCK_TAGS:
            self._flush()

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        if self._in_title:
            self.title += data
            return
        self._buffer.append(data)
        if self._href is not None:
            self._anchor_text.append(data)

    def _flush(self) -> None:
        line = _clean(" ".join(self._buffer))
        if line:
            self.lines.append(line)
        self._buffer = []

    def close(self) -> None:
        super().close()
        self._flush()


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def parse_html(html: str) -> _PageParser:
    parser = _PageParser()
    parser.feed(html)
    parser.close()
    return parser


def extract_listing_html(html: str, base_url: str, pattern: str) -> list[dict[str, Any]]:
    regex = re.compile(pattern, re.I)
    parser = parse_html(html)
    seen: dict[str, dict[str, Any]] = {}
    for href, text in parser.links:
        if not href or href.startswith(("mailto:", "tel:", "javascript:")):
            continue
        url = normalize_url(urljoin(base_url, href.strip()))
        if not regex.search(url):
            continue
        title = re.sub(r"^(ler mais|leia mais|saiba mais|read more|more)\s*[:：»›-]?\s*", "", text, flags=re.I)
        title = title or _title_from_url(url)
        # 卡片式列表常把摘要也包在链接里，太长或被截断（…）时改用链接里的英文短名
        if len(title) < 6 or len(title) > 140 or "..." in title or "…" in title:
            title = _title_from_url(url)
        if url in seen:
            # 同一链接出现多次时保留更长、更像标题的文本
            if len(title) > len(seen[url]["title"]) and len(title) < 300:
                seen[url]["title"] = title
            continue
        seen[url] = {"url": url, "title": title[:300], "publishedAt": None}
    return list(seen.values())[:MAX_ITEMS_PER_SOURCE]


_TRACKING_PARAMS = re.compile(r"^(utm_[a-z]+|fbclid|gclid)$", re.I)


def normalize_url(url: str) -> str:
    """去掉 #片段和 utm_ 之类的跟踪参数，避免同一条通知因链接参数变化被当成新通知。"""
    from urllib.parse import parse_qsl, urlencode, urlunsplit

    parts = urlsplit(urldefrag(url.strip())[0])
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not _TRACKING_PARAMS.match(k)]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))


# 与进口合规相关的关键词：命中的通知在网站和 Issue 里标为“可能相关”，只是提示，不作判断
RELEVANT = re.compile(
    r"\b(soncap|pvoc|pre-?export|pre-?shipment|verification of conformity|conformity|certificate|"
    r"import|export|customs|tariff|levy|fee|charge|permit|licen[cs]e|regulat|compulsory|mandatory|"
    r"directive|gazette|standard mark|hs code|single window|easypass|loa\b|letter of authority|"
    r"building|construction|cement|steel|tile|ceramic|glass|alumin|sanitary|paint|"
    r"suspen|withdraw|ban|deadline|effective|new requirement|"
    # 葡语
    r"importa|exporta|alf[aâ]ndeg|aduaneir|pauta|taxa|imposto|isen[cç]|licen[cç]a|certifica|"
    r"normaliza|qualidade|inspec|inspe[cç]|despacho|decreto|regulamento|portaria|obrigat|"
    r"cimento|a[cç]o\b|cer[aâ]mic|constru|materiais)",
    re.I,
)


def is_relevant(title: str) -> bool:
    return bool(RELEVANT.search(title))


def _title_from_url(url: str) -> str:
    path = urlsplit(url).path.rstrip("/")
    slug = path.rsplit("/", 1)[-1] or url
    slug = re.sub(r"\.(pdf|php|html?)$", "", slug, flags=re.I)
    return _clean(re.sub(r"[-_]+|%20", " ", slug)).capitalize() or url


def extract_listing_rss(xml_text: str) -> list[dict[str, Any]]:
    root = ElementTree.fromstring(xml_text.encode("utf-8"))
    items: list[dict[str, Any]] = []
    for node in root.iter():
        tag = node.tag.rsplit("}", 1)[-1]
        if tag not in {"item", "entry"}:
            continue
        title = link = date_text = ""
        for child in node:
            ctag = child.tag.rsplit("}", 1)[-1]
            if ctag == "title":
                title = _clean("".join(child.itertext()))
            elif ctag == "link":
                link = (child.get("href") or child.text or "").strip()
            elif ctag in {"pubDate", "published", "updated", "date"} and not date_text:
                date_text = (child.text or "").strip()
        if len(title) > 160:  # 有的站点把整段正文放进标题
            title = title[:150].rsplit(" ", 1)[0] + "…"
        if link:
            items.append(
                {"url": normalize_url(link), "title": title or link, "publishedAt": _parse_date(date_text)}
            )
    return items[:MAX_ITEMS_PER_SOURCE]


def _parse_date(text: str) -> str | None:
    if not text:
        return None
    try:
        return parsedate_to_datetime(text).astimezone(TZ).date().isoformat()
    except (TypeError, ValueError):
        pass
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(TZ).date().isoformat()
    except ValueError:
        return None


def page_snapshot(result: FetchResult) -> tuple[str, str, str | None]:
    """返回 (类型, 内容指纹, 文本快照)。PDF 等二进制只记字节指纹。"""
    is_pdf = "pdf" in result.content_type.lower() or result.body[:5] == b"%PDF-"
    if is_pdf or "html" not in result.content_type.lower() and b"<html" not in result.body[:2048].lower():
        return ("pdf" if is_pdf else "file", hashlib.sha256(result.body).hexdigest(), None)
    parser = parse_html(decode(result.body, result.content_type))
    text = "\n".join(_stable_lines(parser.lines))
    return ("html", hashlib.sha256(text.encode("utf-8")).hexdigest(), text)


_VOLATILE = re.compile(
    r"(visitor|visits|views|hits|copyright|©|all rights reserved|last updated|"
    r"\b\d{1,2}:\d{2}(:\d{2})?\b|today is)",
    re.I,
)


def _stable_lines(lines: list[str]) -> list[str]:
    """去掉计数器、时钟、版权年份这类每天都会变的行，减少误报。"""
    return [line for line in lines if not _VOLATILE.search(line)]


# ---------------------------------------------------------------- state


def today() -> str:
    return datetime.now(TZ).date().isoformat()


def now_iso() -> str:
    return datetime.now(TZ).replace(microsecond=0).isoformat()


def item_id(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:12]


def load_json(path: Path, default: Any) -> Any:
    if path.exists():
        return json.loads(path.read_text("utf-8"))
    return default


def collect_watch_pages(root: Path, domains: list[str]) -> list[dict[str, Any]]:
    """从条目来源里挑出官方站点的页面，按 URL 去重并记下引用它的条目。"""
    pages: dict[str, dict[str, Any]] = {}
    for path in sorted((root / "content_seed" / "entries").glob("*.json")):
        entry = json.loads(path.read_text("utf-8"))
        if entry.get("status") not in (None, "published"):
            continue
        for source in entry.get("sources", []):
            url = (source.get("url") or "").strip()
            host = urlsplit(url).hostname or ""
            if not url or not any(host == d or host.endswith("." + d) for d in domains):
                continue
            page = pages.setdefault(
                url,
                {
                    "url": url,
                    "title": source.get("title") or url,
                    "publisher": source.get("publisher") or host,
                    "countries": [],
                    "entries": [],
                },
            )
            for code in entry.get("countries", []):
                if code not in page["countries"]:
                    page["countries"].append(code)
            if entry["slug"] not in page["entries"]:
                page["entries"].append(entry["slug"])
    return sorted(pages.values(), key=lambda p: p["url"])


def with_extra_pages(pages: list[dict[str, Any]], extras: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """加上配置里额外监测的官方页面（还没有条目的国家），不引用任何条目。"""
    known = {p["url"] for p in pages}
    for extra in extras:
        if extra["url"] in known:
            continue
        pages.append(
            {
                "url": extra["url"],
                "title": extra.get("title") or extra["url"],
                "publisher": extra.get("publisher") or (urlsplit(extra["url"]).hostname or ""),
                "countries": list(extra.get("countries", [])),
                "entries": [],
            }
        )
    return pages


@dataclass
class RunReport:
    new_items: list[dict[str, Any]] = field(default_factory=list)
    changed_pages: list[dict[str, Any]] = field(default_factory=list)
    diffs: dict[str, str] = field(default_factory=dict)
    failures: list[str] = field(default_factory=list)

    @property
    def has_news(self) -> bool:
        return bool(self.new_items or self.changed_pages)


def run(
    root: Path,
    fetch: Fetcher = http_fetch,
    sleep: Callable[[float], None] = time.sleep,
    write: bool = True,
) -> tuple[dict[str, Any], RunReport]:
    config = load_json(root / "policy_watch" / "sources.json", {})
    feed_path = root / "policy_watch" / "feed.json"
    snapshots_dir = root / "policy_watch" / "snapshots"
    previous = load_json(feed_path, {})
    report = RunReport()
    run_day, run_at = today(), now_iso()

    prev_sources = {s["id"]: s for s in previous.get("sources", [])}
    prev_items = previous.get("items", [])
    items_by_source: dict[str, list[dict[str, Any]]] = {}
    for item in prev_items:
        items_by_source.setdefault(item["sourceId"], []).append(item)

    first_request = True

    def polite_fetch(url: str) -> FetchResult:
        nonlocal first_request
        if not first_request:
            sleep(REQUEST_GAP_SECONDS)
        first_request = False
        return fetch(url)

    sources_out: list[dict[str, Any]] = []
    for listing in config.get("listings", []):
        prev = prev_sources.get(listing["id"], {})
        status = {
            key: listing.get(key)
            for key in ("id", "country", "agency", "name", "url", "homepage", "kind")
        }
        status.update(
            {
                "status": "failed",
                "httpStatus": None,
                "error": "",
                "lastAttemptAt": run_at,
                "lastSuccessAt": prev.get("lastSuccessAt"),
                "itemCount": 0,
            }
        )
        result = polite_fetch(listing["url"])
        status["httpStatus"] = result.status
        found: list[dict[str, Any]] = []
        if result.ok:
            text = decode(result.body, result.content_type)
            try:
                if listing["kind"] == "rss":
                    found = extract_listing_rss(text)
                else:
                    found = extract_listing_html(
                        text, result.final_url or listing["url"], listing["link_pattern"]
                    )
            except ElementTree.ParseError:
                status["error"] = "返回的不是有效的 RSS（可能被拦截页替代）"
            else:
                if found:
                    status["status"] = "ok"
                    status["lastSuccessAt"] = run_at
                else:
                    status["error"] = "页面能打开，但没有找到通知链接（可能是拦截页或改版）"
        else:
            status["error"] = result.error

        known = {i["url"]: i for i in items_by_source.get(listing["id"], [])}
        baseline = not known  # 第一次成功抓到时，已有的通知只作为基线，不算“新发现”
        merged = list(known.values())
        for entry in found:
            if entry["url"] in known:
                existing = known[entry["url"]]
                existing["relevant"] = is_relevant(entry["title"] or existing["title"])
                existing["title"] = entry["title"] or existing["title"]
                existing["publishedAt"] = entry["publishedAt"] or existing.get("publishedAt")
                existing["lastSeen"] = run_day
                continue
            item = {
                "id": item_id(entry["url"]),
                "sourceId": listing["id"],
                "country": listing["country"],
                "agency": listing["agency"],
                "title": entry["title"],
                "url": entry["url"],
                "publishedAt": entry["publishedAt"],
                "firstSeen": run_day,
                "lastSeen": run_day,
                "baseline": baseline,
                "relevant": is_relevant(entry["title"]),
            }
            merged.append(item)
            if not baseline:
                report.new_items.append(item)
        merged.sort(key=lambda i: (i.get("publishedAt") or i["firstSeen"], i["firstSeen"]), reverse=True)
        items_by_source[listing["id"]] = merged[: MAX_ITEMS_PER_SOURCE * 2]
        status["itemCount"] = len(items_by_source[listing["id"]])
        if status["status"] != "ok":
            report.failures.append(f"{listing['name']}：{status['error']}")
        sources_out.append(status)

    prev_pages = {p["url"]: p for p in previous.get("pages", [])}
    pages_out: list[dict[str, Any]] = []
    watched = with_extra_pages(
        collect_watch_pages(root, config.get("watch_domains", [])), config.get("extra_pages", [])
    )
    for page in watched:
        prev = prev_pages.get(page["url"], {})
        record = {
            **page,
            "status": "failed",
            "httpStatus": None,
            "error": "",
            "kind": prev.get("kind"),
            "hash": prev.get("hash"),
            "lastAttemptAt": run_at,
            "lastSuccessAt": prev.get("lastSuccessAt"),
            "firstCheckedAt": prev.get("firstCheckedAt"),
            "lastChangedAt": prev.get("lastChangedAt"),
        }
        result = polite_fetch(page["url"])
        record["httpStatus"] = result.status
        if result.ok:
            kind, digest, text = page_snapshot(result)
            record.update({"status": "ok", "kind": kind, "lastSuccessAt": run_at})
            record["firstCheckedAt"] = record["firstCheckedAt"] or run_day
            snap = snapshots_dir / f"{item_id(page['url'])}.txt"
            if prev.get("hash") and prev["hash"] != digest:
                record["lastChangedAt"] = run_day
                report.changed_pages.append(record)
                if text is not None and snap.exists():
                    report.diffs[page["url"]] = _diff(snap.read_text("utf-8"), text)
            record["hash"] = digest
            if text is not None and write:
                snapshots_dir.mkdir(parents=True, exist_ok=True)
                snap.write_text(text + "\n", "utf-8")
        else:
            record["error"] = result.error
            report.failures.append(f"{page['publisher']} · {page['title']}：{result.error}")
        pages_out.append(record)

    items = [i for group in items_by_source.values() for i in group]
    items.sort(key=lambda i: (i["firstSeen"], i.get("publishedAt") or ""), reverse=True)
    feed = {
        "generatedAt": run_at,
        "baselineAt": previous.get("baselineAt") or run_day,
        "note": "自动抓取，未经人工核实。只记录官方页面上出现的通知和页面变化，不代表条目内容已更新。",
        "sources": sources_out,
        "items": items,
        "pages": pages_out,
    }
    if write:
        feed_path.parent.mkdir(parents=True, exist_ok=True)
        feed_path.write_text(json.dumps(feed, ensure_ascii=False, indent=1) + "\n", "utf-8")
    return feed, report


def _diff(before: str, after: str, limit: int = 40) -> str:
    import difflib

    lines = list(
        difflib.unified_diff(before.splitlines(), after.splitlines(), "上次", "本次", n=1, lineterm="")
    )
    if len(lines) > limit:
        lines = lines[:limit] + [f"…（还有 {len(lines) - limit} 行，见提交记录里的快照文件）"]
    return "\n".join(lines)


def render_report(feed: dict[str, Any], report: RunReport) -> str:
    entries_by_country: dict[str, set[str]] = {}
    for page in feed["pages"]:
        for code in page["countries"]:
            entries_by_country.setdefault(code, set()).update(page["entries"])
    out = [
        "> 自动抓取，未经人工核实。请打开原文判断是否影响条目；确认后再手动修改条目和核验日期。",
        "",
    ]
    if report.new_items:
        out.append(f"## 新通知（{len(report.new_items)} 条）")
        for item in sorted(report.new_items, key=lambda i: not i.get("relevant")):
            related = ", ".join(f"`{s}`" for s in sorted(entries_by_country.get(item["country"], [])))
            date = f"，发布 {item['publishedAt']}" if item.get("publishedAt") else ""
            tag = "【可能相关】" if item.get("relevant") else ""
            out.append(f"- {tag}**{item['agency']}**：[{item['title']}]({item['url']}){date}")
            if related:
                out.append(f"  - 同国家条目：{related}")
        out.append("")
    if report.changed_pages:
        out.append(f"## 条目引用的官方页面有变化（{len(report.changed_pages)} 个）")
        for page in report.changed_pages:
            entries = ", ".join(f"`{s}`" for s in page["entries"]) or "无（额外监测页面）"
            out.append(f"- [{page['publisher']} · {page['title']}]({page['url']})，引用条目：{entries}")
            diff = report.diffs.get(page["url"])
            if diff:
                out += ["", "  <details><summary>文字变化</summary>", "", "  ```diff"]
                out += [f"  {line}" for line in diff.splitlines()]
                out += ["  ```", "", "  </details>"]
            elif page.get("kind") in {"pdf", "file"}:
                out.append("  - 文件内容变了（PDF 无法逐行对比），请打开原文查看。")
        out.append("")
    if report.failures:
        out.append(f"## 本次没抓到的站点（{len(report.failures)} 个）")
        out += [f"- {line}" for line in report.failures]
        out.append("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="抓取各国官方通知页，记录新通知和来源页变化")
    parser.add_argument("--root", default="..", help="仓库根目录")
    parser.add_argument("--report", help="把本次结果写成 Markdown（用于开 Issue）")
    parser.add_argument("--dry-run", action="store_true", help="只抓取和汇报，不写 feed 和快照")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    feed, report = run(root, write=not args.dry_run)
    ok_sources = sum(1 for s in feed["sources"] if s["status"] == "ok")
    ok_pages = sum(1 for p in feed["pages"] if p["status"] == "ok")
    print(f"列表页：{ok_sources}/{len(feed['sources'])} 抓取成功")
    for s in feed["sources"]:
        mark = "✓" if s["status"] == "ok" else "✗"
        print(f"  {mark} {s['name']}  HTTP {s['httpStatus']}  {s['itemCount']} 条  {s['error']}")
    print(f"来源页：{ok_pages}/{len(feed['pages'])} 抓取成功")
    for p in feed["pages"]:
        mark = "✓" if p["status"] == "ok" else "✗"
        print(f"  {mark} {p['url']}  HTTP {p['httpStatus']}  {p['error']}")
    print(f"新通知 {len(report.new_items)} 条，来源页变化 {len(report.changed_pages)} 个")
    if args.report:
        Path(args.report).write_text(render_report(feed, report), "utf-8")
    github_output = os.environ.get("GITHUB_OUTPUT")
    if github_output:
        with open(github_output, "a", encoding="utf-8") as fh:
            fh.write(f"news={'true' if report.has_news else 'false'}\n")
            fh.write(f"new_items={len(report.new_items)}\n")
            fh.write(f"changed_pages={len(report.changed_pages)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
