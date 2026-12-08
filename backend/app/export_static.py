"""Export the public API as static JSON for GitHub Pages.

Builds a throwaway SQLite database from ``content_seed``, calls the real
FastAPI routes in-process (so every business rule stays in one place), and
writes the responses under ``--out``.

Usage:
    python -m app.export_static --source ../content_seed --out ../frontend/public/data

Files written (all are the ``data`` part of the API envelope):
    meta.json                 build date (Asia/Shanghai) + counts
    home.json, catalog.json, stats.json, providers.json
    entries/<slug>.json       entry detail
    countries/<CODE>.json     country page (only countries with public entries)
    paths/<slug>.json
    sources.json              every public source (unpaged)
    changelogs.json           every public changelog (unpaged)
    policy.json               official-notice watch feed (policy_watch/feed.json)
    controls.json             country core-control cards (content_seed/country_controls.json)
    ports.json, ports/<slug>.json  port index and pages (content_seed/ports/)
    index.json                every public entry card + raw text for in-browser
                              filtering and search, plus per-category facets
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any


def _write(out: Path, rel: str, data: Any) -> None:
    target = out / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf-8")


def _prepare_database(source: Path, workdir: Path) -> None:
    os.environ["DATABASE_URL"] = f"sqlite:///{workdir / 'export.sqlite3'}"
    from alembic import command
    from alembic.config import Config

    from .core.config import BACKEND_ROOT
    from .db.session import reset_engine, session_scope
    from .services.importer import ImportError_, import_content

    reset_engine()
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    command.upgrade(cfg, "head")
    try:
        with session_scope() as session:
            import_content(session, source, dry_run=False)
    except ImportError_ as exc:
        print("导入校验失败：", file=sys.stderr)
        for line in exc.errors:
            print(f"  {line}", file=sys.stderr)
        raise SystemExit(1) from exc


def _get(client: Any, path: str) -> Any:
    response = client.get(f"/api/v1{path}")
    if response.status_code != 200:
        raise RuntimeError(f"GET {path} -> {response.status_code}: {response.text[:200]}")
    return response.json()["data"]


def _all_pages(client: Any, path: str) -> list[dict]:
    items: list[dict] = []
    page = 1
    while True:
        data = _get(client, f"{path}?page={page}&page_size=100")
        items.extend(data["items"])
        if len(items) >= data["total"] or not data["items"]:
            return items
        page += 1


def _search_index(today_cards: list[dict]) -> list[dict]:
    """Raw texts per entry, matching the fields services/search.py inspects."""
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    from .db.session import session_scope
    from .models import Entry
    from .services.normalize import markdown_to_text

    by_slug = {card["slug"]: card for card in today_cards}
    rows: list[dict] = []
    with session_scope() as session:
        stmt = select(Entry).where(Entry.slug.in_(list(by_slug))).options(
            selectinload(Entry.steps), selectinload(Entry.sources)
        )
        texts = {
            entry.slug: {
                "body": markdown_to_text(entry.body_md),
                "scope": entry.scope,
                "steps_search": " ".join(f"{s.title} {s.detail}" for s in entry.steps),
                "steps": " ".join(f"{s.title}：{s.detail}" for s in entry.steps),
                "sources": " ".join(s.quote for s in entry.sources),
            }
            for entry in session.scalars(stmt)
        }
    for card in today_cards:
        rows.append({"card": card, "text": texts[card["slug"]]})
    return rows


def _policy_feed(path: Path) -> dict:
    """官方动态：定时任务写在 policy_watch/feed.json；还没跑过时给空结构。"""
    if path.exists():
        return json.loads(path.read_text("utf-8"))
    return {
        "generatedAt": None,
        "baselineAt": None,
        "note": "官方动态监测尚未运行。",
        "sources": [],
        "items": [],
        "pages": [],
    }


def export(source: Path, out: Path) -> dict:
    from fastapi.testclient import TestClient

    from .core.clock import SystemClock
    from .main import create_app

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    app = create_app()
    client = TestClient(app)
    today = SystemClock().today().isoformat()

    home = _get(client, "/home")
    catalog = _get(client, "/catalog")
    stats = _get(client, "/stats")
    providers = _get(client, "/providers")
    _write(out, "home.json", home)
    _write(out, "catalog.json", catalog)
    _write(out, "stats.json", stats)
    _write(out, "providers.json", providers)

    cards = _all_pages(client, "/entries")
    for card in cards:
        _write(out, f"entries/{card['slug']}.json", _get(client, f"/entries/{card['slug']}"))

    exported_countries = []
    for country in catalog["countries"]:
        response = client.get(f"/api/v1/countries/{country['code']}")
        if response.status_code == 200:
            _write(out, f"countries/{country['code']}.json", response.json()["data"])
            exported_countries.append(country["code"])

    for path in catalog["paths"]:
        _write(out, f"paths/{path['slug']}.json", _get(client, f"/paths/{path['slug']}"))

    _write(out, "sources.json", _all_pages(client, "/sources"))
    _write(out, "changelogs.json", _all_pages(client, "/changelogs"))

    facets = {"": _get(client, "/entries?page_size=1")["facets"]}
    for category in catalog["categories"]:
        facets[category["slug"]] = _get(
            client, f"/entries?category={category['slug']}&page_size=1"
        )["facets"]
    _write(
        out,
        "index.json",
        {"today": today, "entries": _search_index(cards), "facets": facets},
    )

    from .static_extras import ExtrasError, build_extras

    try:
        extras = build_extras(source, cards)
    except ExtrasError as exc:
        print("核心管控 / 港口内容校验失败：", file=sys.stderr)
        for line in exc.errors:
            print(f"  {line}", file=sys.stderr)
        raise SystemExit(1) from exc
    _write(out, "controls.json", extras["controls"])
    _write(out, "ports.json", extras["ports"])
    for slug, page in extras["port_pages"].items():
        _write(out, f"ports/{slug}.json", page)

    _write(out, "policy.json", _policy_feed(source.parent / "policy_watch" / "feed.json"))

    meta = {
        "built_on": today,
        "entries": len(cards),
        "countries": exported_countries,
        "paths": [p["slug"] for p in catalog["paths"]],
        "ports": [p["slug"] for p in extras["ports"]],
    }
    _write(out, "meta.json", meta)
    return meta


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.export_static")
    parser.add_argument("--source", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    source = Path(args.source).resolve()
    out = Path(args.out).resolve()
    with tempfile.TemporaryDirectory(
        prefix="abm-export-", ignore_cleanup_errors=True
    ) as workdir:
        _prepare_database(source, Path(workdir))
        meta = export(source, out)
    print(f"已导出静态数据到 {out}：{json.dumps(meta, ensure_ascii=False)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
