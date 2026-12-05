"""Importer: real seed baseline, idempotency, and controlled failures."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.db.session import session_scope
from app.models import (
    Category,
    Changelog,
    Country,
    Entry,
    EntryRelation,
    EntryStep,
    Path as PathModel,
    PathStep,
    Provider,
    Source,
    Submission,
)
from app.services.importer import ImportError_, import_content

from .conftest import SEED

BASELINE = {
    "categories": 12,
    "entries": 14,
    "countries": 11,
    "paths": 3,
    "providers": 3,
    "changelogs": 14,
    "sources": 87,
}


def _counts(session) -> dict[str, int]:
    return {
        "categories": session.scalar(select(func.count()).select_from(Category)),
        "entries": session.scalar(select(func.count()).select_from(Entry)),
        "countries": session.scalar(select(func.count()).select_from(Country)),
        "paths": session.scalar(select(func.count()).select_from(PathModel)),
        "providers": session.scalar(select(func.count()).select_from(Provider)),
        "changelogs": session.scalar(select(func.count()).select_from(Changelog)),
        "sources": session.scalar(select(func.count()).select_from(Source)),
    }


def test_import_twice_keeps_baseline_counts(engine) -> None:
    for _ in range(2):
        with session_scope() as session:
            import_content(session, SEED)
    with session_scope() as session:
        assert _counts(session) == BASELINE


def test_dry_run_writes_nothing(engine) -> None:
    with session_scope() as session:
        report = import_content(session, SEED, dry_run=True)
        session.rollback()
    assert report.entries == 14 and report.sources == 87
    with session_scope() as session:
        assert session.scalar(select(func.count()).select_from(Entry)) == 0


def test_original_text_quotes_and_nulls_survive(engine, seeded) -> None:
    with session_scope() as session:
        kenya = session.get(Entry, "kenya-pvoc-building-materials")
        assert kenya is not None
        assert kenya.title == "肯尼亚建材 PVoC 合格评定"
        assert kenya.cost is None and kenya.duration is None
        assert kenya.cost_kind == "unknown"
        assert kenya.effective_from is None
        assert kenya.review_cycle_days == 30
        raw = json.loads((SEED / "entries/kenya-pvoc-building-materials.json").read_text("utf-8"))
        assert kenya.body_md == raw["bodyMd"]
        assert list(kenya.pitfalls) == raw["pitfalls"]

        sources = list(
            session.scalars(
                select(Source)
                .where(Source.entry_slug == kenya.slug)
                .order_by(Source.position)
            )
        )
        assert len(sources) == 11
        assert [source.position for source in sources] == list(range(1, 12))
        for index, source in enumerate(sources):
            assert source.publisher == raw["sources"][index]["publisher"]
            assert source.url == raw["sources"][index]["url"]
            assert source.quote == raw["sources"][index]["quote"]
            assert source.url.startswith("https://")
        assert any(source.published_at is None for source in sources)

        # same URL may legitimately back several distinct quotes
        urls = [source.url for source in sources]
        assert len(urls) > len(set(urls))


def test_cost_kind_classification(engine, seeded) -> None:
    with session_scope() as session:
        kinds = {
            slug: kind
            for slug, kind in session.execute(select(Entry.slug, Entry.cost_kind)).all()
        }
    assert kinds["nigeria-soncap-building-materials"] == "paid"
    assert kinds["uganda-pvoc-building-materials"] == "paid"
    assert [slug for slug, kind in kinds.items() if kind == "unknown"].__len__() == 11
    assert "free" not in kinds.values()


def test_relations_steps_and_paths_keep_source_order(engine, seeded) -> None:
    with session_scope() as session:
        relations = list(
            session.scalars(
                select(EntryRelation.related_slug)
                .where(EntryRelation.entry_slug == "kenya-pvoc-building-materials")
                .order_by(EntryRelation.position)
            )
        )
        assert relations == [
            "kenya-customs-clearance",
            "tanzania-pvoc-building-materials",
            "uganda-pvoc-building-materials",
        ]
        steps = list(
            session.scalars(
                select(EntryStep.sort_order)
                .where(EntryStep.entry_slug == "kenya-pvoc-building-materials")
                .order_by(EntryStep.sort_order)
            )
        )
        assert steps == [1, 2, 3, 4]
        path_steps = list(
            session.scalars(
                select(PathStep.entry_slug)
                .where(PathStep.path_slug == "east-africa-conformity-assessment")
                .order_by(PathStep.sort_order)
            )
        )
        assert path_steps == [
            "kenya-pvoc-building-materials",
            "tanzania-pvoc-building-materials",
            "uganda-pvoc-building-materials",
        ]


def _broken_seed(tmp_path: Path, mutate) -> Path:
    target = tmp_path / "seed"
    shutil.copytree(SEED, target)
    mutate(target)
    return target


def _assert_import_fails(engine, source: Path, needle: str) -> None:
    with pytest.raises(ImportError_) as excinfo:
        with session_scope() as session:
            import_content(session, source)
    assert any(needle in message for message in excinfo.value.errors), excinfo.value.errors


def test_invalid_date_fails(engine, tmp_path: Path) -> None:
    def mutate(target: Path) -> None:
        path = target / "entries/kenya-customs-clearance.json"
        data = json.loads(path.read_text("utf-8"))
        data["lastVerified"] = "2026-02-30"
        path.write_text(json.dumps(data, ensure_ascii=False), "utf-8")

    _assert_import_fails(engine, _broken_seed(tmp_path, mutate), "lastVerified")


def test_duplicate_slug_fails(engine, tmp_path: Path) -> None:
    def mutate(target: Path) -> None:
        path = target / "entries/kenya-customs-clearance.json"
        data = json.loads(path.read_text("utf-8"))
        data["slug"] = "kenya-pvoc-building-materials"
        (target / "entries/zz-duplicate.json").write_text(
            json.dumps(data, ensure_ascii=False), "utf-8"
        )

    _assert_import_fails(engine, _broken_seed(tmp_path, mutate), "重复的条目 slug")


def test_unknown_category_foreign_key_fails(engine, tmp_path: Path) -> None:
    def mutate(target: Path) -> None:
        path = target / "entries/kenya-customs-clearance.json"
        data = json.loads(path.read_text("utf-8"))
        data["categoryId"] = "does-not-exist"
        path.write_text(json.dumps(data, ensure_ascii=False), "utf-8")

    _assert_import_fails(engine, _broken_seed(tmp_path, mutate), "分类 does-not-exist 不存在")


def test_draft_reference_fails(engine, tmp_path: Path) -> None:
    def mutate(target: Path) -> None:
        path = target / "entries/kenya-customs-clearance.json"
        data = json.loads(path.read_text("utf-8"))
        data["status"] = "draft"
        path.write_text(json.dumps(data, ensure_ascii=False), "utf-8")

    _assert_import_fails(engine, _broken_seed(tmp_path, mutate), "不是公开条目")


def test_non_sequential_steps_fail(engine, tmp_path: Path) -> None:
    def mutate(target: Path) -> None:
        path = target / "entries/kenya-customs-clearance.json"
        data = json.loads(path.read_text("utf-8"))
        data["steps"][1]["order"] = 5
        path.write_text(json.dumps(data, ensure_ascii=False), "utf-8")

    _assert_import_fails(engine, _broken_seed(tmp_path, mutate), "步骤编号须从 1 连续递增")


def test_http_source_url_fails(engine, tmp_path: Path) -> None:
    def mutate(target: Path) -> None:
        path = target / "entries/kenya-customs-clearance.json"
        data = json.loads(path.read_text("utf-8"))
        data["sources"][0]["url"] = "http://insecure.example.com/a"
        path.write_text(json.dumps(data, ensure_ascii=False), "utf-8")

    _assert_import_fails(engine, _broken_seed(tmp_path, mutate), "必须使用 HTTPS")


def test_failed_import_does_not_modify_existing_rows(engine, seeded, tmp_path: Path) -> None:
    with session_scope() as session:
        before = _counts(session)
        original_title = session.get(Entry, "kenya-customs-clearance").title

    def mutate(target: Path) -> None:
        path = target / "entries/kenya-customs-clearance.json"
        data = json.loads(path.read_text("utf-8"))
        data["title"] = "被篡改的标题"
        data["lastVerified"] = "not-a-date"
        path.write_text(json.dumps(data, ensure_ascii=False), "utf-8")

    _assert_import_fails(engine, _broken_seed(tmp_path, mutate), "lastVerified")
    with session_scope() as session:
        assert _counts(session) == before
        assert session.get(Entry, "kenya-customs-clearance").title == original_title


def test_import_keeps_submissions(engine, seeded) -> None:
    from app.services.submissions import create_submission

    with session_scope() as session:
        created = create_submission(
            session,
            {
                "type": "correction",
                "entry_slug": "kenya-customs-clearance",
                "description": "测试保留",
            },
        )
    with session_scope() as session:
        import_content(session, SEED)
    with session_scope() as session:
        assert session.get(Submission, created["id"]) is not None


def test_changelog_import_key_distinguishes_same_day_changes(engine, seeded, tmp_path: Path) -> None:
    def mutate(target: Path) -> None:
        path = target / "changelogs.json"
        data = json.loads(path.read_text("utf-8"))
        extra = dict(data[0])
        extra["after"] = "同日同类型的另一条变更说明。"
        data.append(extra)
        path.write_text(json.dumps(data, ensure_ascii=False), "utf-8")

    source = _broken_seed(tmp_path, mutate)
    with session_scope() as session:
        import_content(session, source)
    with session_scope() as session:
        assert session.scalar(select(func.count()).select_from(Changelog)) == 15
