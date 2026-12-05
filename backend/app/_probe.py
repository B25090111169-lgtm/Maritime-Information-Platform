"""临时：在 GitHub 运行器上探测候选站点（之后删除）。"""
import sys
from app.policy_watch import http_fetch, decode, parse_html, normalize_url
from urllib.parse import urljoin

URLS = sys.argv[1:]
for url in URLS:
    r = http_fetch(url)
    print(f"=== {url} ok={r.ok} status={r.status} ct={r.content_type[:40]} final={r.final_url} err={r.error}")
    if r.ok:
        text = decode(r.body, r.content_type)
        if "xml" in r.content_type or text.lstrip().startswith("<?xml"):
            print("   [XML]", text[:300].replace("\n", " "))
            continue
        p = parse_html(text)
        print("   title:", p.title.strip()[:100])
        seen = set()
        n = 0
        for href, t in p.links:
            u = normalize_url(urljoin(r.final_url or url, href or ""))
            if u in seen or not t or len(t) < 12:
                continue
            seen.add(u); n += 1
            print("   -", t[:90], "|", u[:120])
            if n >= 25:
                break
