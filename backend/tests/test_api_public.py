"""Public API: envelope, public boundary, filters, 404s, pagination."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.core.clock import FixedClock
from app.db.session import session_scope
from app.models import Entry


def _data(response) -> dict:
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"data"}
    return body["data"]


def test_health_ok(client: TestClient) -> None:
    data = _data(client.get("/api/v1/health"))
    assert data["status"] == "ok"
    # Capability flags only; health never probes the upstream model or Zhihu.
    assert data["agent"] == {
        "enabled": False,
        "llm_configured": False,
        "state_secret_configured": False,
    }
    assert data["zhihu"] == {
        "enabled": False,
        "content_configured": False,
        "oauth_configured": False,
    }


def test_home_carries_every_dynamic_block(seeded_client: TestClient) -> None:
    data = _data(seeded_client.get("/api/v1/home"))
    assert len(data["categories"]) == 12
    assert [c["slug"] for c in data["categories"]][:2] == [
        "import-market-access",
        "product-certification",
    ]
    assert len(data["featured_paths"]) == 3
    assert len(data["recent_changes"]) == 6
    assert len(data["latest_entries"]) == 5
    assert [entry["slug"] for entry in data["latest_entries"]] == [
        "angola-cement-certification",
        "angola-customs-clearance",
        "cabo-verde-import-basics",
        "guinea-bissau-import-basics",
        "mozambique-cap-building-materials",
    ]


def test_catalog_shape(seeded_client: TestClient) -> None:
    data = _data(seeded_client.get("/api/v1/catalog"))
    assert len(data["countries"]) == 11
    assert data["countries"][0] == {"code": "AO", "name": "安哥拉"}
    assert set(data["categories"][0]) == {"id", "slug", "name", "parent_id", "order"}


def test_entries_pagination_and_sort(seeded_client: TestClient) -> None:
    data = _data(seeded_client.get("/api/v1/entries", params={"page_size": 2}))
    assert data["total"] == 14 and data["page"] == 1 and data["page_size"] == 2
    assert len(data["items"]) == 2
    far = _data(seeded_client.get("/api/v1/entries", params={"page": 9, "page_size": 2}))
    assert far["items"] == [] and far["total"] == 14


def test_entries_facets_scoped_to_category(seeded_client: TestClient) -> None:
    data = _data(
        seeded_client.get("/api/v1/entries", params={"category": "product-certification"})
    )
    assert data["total"] == 7
    assert data["facets"]["countries"] == ["AO", "KE", "MZ", "NG", "TZ", "UG", "ZA"]
    assert all(isinstance(value, str) for value in data["facets"]["industries"])


def test_known_baseline_filter_and_combination(seeded_client: TestClient) -> None:
    data = _data(
        seeded_client.get(
            "/api/v1/entries",
            params={"category": "product-certification", "country": "KE"},
        )
    )
    assert [item["slug"] for item in data["items"]] == ["kenya-pvoc-building-materials"]


def test_filters_are_and_combined(seeded_client: TestClient) -> None:
    data = _data(
        seeded_client.get(
            "/api/v1/entries", params={"country": "KE", "cost": "paid"}
        )
    )
    assert data["items"] == [] and data["total"] == 0


def test_unknown_category_is_404_but_empty_category_is_not(seeded_client: TestClient) -> None:
    missing = seeded_client.get("/api/v1/entries", params={"category": "no-such-category"})
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"

    empty = _data(seeded_client.get("/api/v1/entries", params={"category": "warehousing"}))
    assert empty["total"] == 0 and empty["items"] == []


def test_invalid_query_parameter_is_422(seeded_client: TestClient) -> None:
    response = seeded_client.get("/api/v1/entries", params={"page_size": 500})
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert "page_size" in body["error"]["fields"]


def test_entry_detail_contains_sources_and_related(seeded_client: TestClient) -> None:
    data = _data(seeded_client.get("/api/v1/entries/kenya-pvoc-building-materials"))
    assert data["cost"] is None and data["cost_kind"] == "unknown"
    assert data["effective_from"] is None
    assert len(data["sources"]) == 11
    assert [step["order"] for step in data["steps"]] == [1, 2, 3, 4]
    assert [related["slug"] for related in data["related_entries"]] == [
        "kenya-customs-clearance",
        "tanzania-pvoc-building-materials",
        "uganda-pvoc-building-materials",
    ]
    assert "search_text" not in data


def test_unknown_entry_is_404(seeded_client: TestClient) -> None:
    response = seeded_client.get("/api/v1/entries/not-a-real-entry")
    assert response.status_code == 404


def test_country_sections_are_fixed_and_deduplicated(seeded_client: TestClient) -> None:
    data = _data(seeded_client.get("/api/v1/countries/KE"))
    assert [section["key"] for section in data["sections"]] == [
        "access",
        "tax",
        "logistics",
        "payment",
    ]
    assert data["name"] == "肯尼亚"
    access = next(s for s in data["sections"] if s["key"] == "access")
    tax = next(s for s in data["sections"] if s["key"] == "tax")
    assert [entry["slug"] for entry in access["entries"]] == ["kenya-pvoc-building-materials"]
    assert [entry["slug"] for entry in tax["entries"]] == ["kenya-customs-clearance"]
    for section in data["sections"]:
        slugs = [entry["slug"] for entry in section["entries"]]
        assert len(slugs) == len(set(slugs))


def test_country_code_is_case_insensitive_and_unknown_is_404(seeded_client: TestClient) -> None:
    assert _data(seeded_client.get("/api/v1/countries/ke"))["code"] == "KE"
    assert seeded_client.get("/api/v1/countries/ZZ").status_code == 404


def test_path_steps_resolve_entries(seeded_client: TestClient) -> None:
    data = _data(seeded_client.get("/api/v1/paths/kenya-building-materials-clearance"))
    assert [step["order"] for step in data["steps"]] == [1, 2]
    assert data["steps"][0]["entry"]["slug"] == "kenya-pvoc-building-materials"
    assert seeded_client.get("/api/v1/paths/nope").status_code == 404


def test_providers_with_facets_and_and_filter(seeded_client: TestClient) -> None:
    data = _data(seeded_client.get("/api/v1/providers"))
    assert [item["id"] for item in data["items"]] == ["sgs", "intertek", "cotecna"]
    assert data["facets"]["countries"] == ["KE", "NG", "TZ", "UG"]
    filtered = _data(
        seeded_client.get("/api/v1/providers", params={"country": "NG", "service": "肯尼亚 PVoC"})
    )
    assert [item["id"] for item in filtered["items"]] == ["intertek", "cotecna"]
    none_match = _data(
        seeded_client.get("/api/v1/providers", params={"country": "TZ", "service": "肯尼亚 PVoC"})
    )
    assert none_match["items"] == []


def test_sources_pagination_keeps_same_url_records(seeded_client: TestClient) -> None:
    data = _data(seeded_client.get("/api/v1/sources", params={"page_size": 100}))
    assert data["total"] == 87 and len(data["items"]) == 87
    urls = [item["url"] for item in data["items"]]
    assert len(urls) > len(set(urls))
    assert all(item["entry_title"] for item in data["items"])
    assert any(item["published_at"] is None for item in data["items"])

    scoped = _data(
        seeded_client.get("/api/v1/sources", params={"entry_slug": "kenya-customs-clearance"})
    )
    assert scoped["total"] == 4
    assert seeded_client.get("/api/v1/sources", params={"entry_slug": "ghost"}).status_code == 404


def test_changelogs_are_date_descending(seeded_client: TestClient) -> None:
    data = _data(seeded_client.get("/api/v1/changelogs"))
    assert data["total"] == 14
    dates = [item["date"] for item in data["items"]]
    assert dates == sorted(dates, reverse=True)
    assert data["items"][0]["before"] is None
    assert data["items"][0]["entry_title"]


def test_stats_counts_only_public_records(seeded_client: TestClient) -> None:
    assert _data(seeded_client.get("/api/v1/stats")) == {
        "public_entry_count": 14,
        "source_count": 87,
        "changelog_count": 14,
    }


def test_unknown_api_path_is_json_404(client: TestClient) -> None:
    response = client.get("/api/v1/nope")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


@pytest.fixture()
def with_fixtures(seeded, engine) -> None:
    """Add a draft, an expired and a due entry (clearly test-only fixtures)."""
    with session_scope() as session:
        template = session.get(Entry, "kenya-customs-clearance")
        for slug, status, last_verified, cycle in (
            ("test-only-draft-entry", "draft", date(2026, 11, 28), 30),
            ("test-only-expired-entry", "expired", date(2026, 11, 28), 30),
            ("test-only-due-entry", "published", date(2026, 10, 31), 30),
        ):
            session.add(
                Entry(
                    slug=slug,
                    category_id=template.category_id,
                    title=f"[test_only] {slug}",
                    summary="合成测试夹具，不是可发布内容。",
                    body_md="合成测试夹具。",
                    scope="合成测试夹具。",
                    cost=None,
                    cost_kind="unknown",
                    duration=None,
                    pitfalls=[],
                    effective_from=None,
                    last_verified=last_verified,
                    review_cycle_days=cycle,
                    status=status,
                    search_text=f"{slug} 合成测试夹具 pvoc",
                )
            )


def test_draft_never_leaks_and_expired_is_marked(with_fixtures, client: TestClient) -> None:
    listed = _data(client.get("/api/v1/entries", params={"page_size": 100}))
    slugs = [item["slug"] for item in listed["items"]]
    assert "test-only-draft-entry" not in slugs
    assert "test-only-expired-entry" in slugs
    assert listed["total"] == 16

    assert client.get("/api/v1/entries/test-only-draft-entry").status_code == 404
    expired = _data(client.get("/api/v1/entries/test-only-expired-entry"))
    assert expired["review_state"] == "expired" and expired["status"] == "expired"

    searched = _data(client.get("/api/v1/search", params={"q": "合成测试夹具"}))
    assert all(hit["entry"]["slug"] != "test-only-draft-entry" for hit in searched["items"])
    assert _data(client.get("/api/v1/stats"))["public_entry_count"] == 16


def test_due_today_counts_as_due_not_expired(with_fixtures, app, client: TestClient) -> None:
    app.dependency_overrides[deps.get_clock] = lambda: FixedClock(date(2026, 11, 30))
    data = _data(client.get("/api/v1/entries/test-only-due-entry"))
    assert data["review_due_date"] == "2026-11-30"
    assert data["review_state"] == "due" and data["status"] == "published"

    app.dependency_overrides[deps.get_clock] = lambda: FixedClock(date(2026, 11, 29))
    assert _data(client.get("/api/v1/entries/test-only-due-entry"))["review_state"] == "current"


def test_database_failure_is_503_not_empty_data(seeded_client: TestClient, engine) -> None:
    from app.db import session as db_session

    db_session.reset_engine()  # simulate the file disappearing mid-flight
    import os

    os.environ["DATABASE_URL"] = "sqlite:////nonexistent-dir/missing.sqlite3"
    try:
        response = seeded_client.get("/api/v1/entries")
        assert response.status_code == 503
        body = response.json()
        assert body["error"]["code"] == "SERVICE_UNAVAILABLE"
        assert "sqlite" not in body["error"]["message"].lower()
    finally:
        db_session.reset_engine()


def test_security_and_cache_headers_on_api_responses(seeded_client: TestClient) -> None:
    health_res = seeded_client.get("/api/v1/health")
    assert health_res.status_code == 200
    assert health_res.headers["x-content-type-options"] == "nosniff"
    assert health_res.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert health_res.headers["x-frame-options"] == "DENY"
    assert health_res.headers["cache-control"] == "no-store"

    home_res = seeded_client.get("/api/v1/home")
    assert home_res.status_code == 200
    assert home_res.headers["x-content-type-options"] == "nosniff"
    assert home_res.headers["cache-control"] == "no-cache"


def test_entries_sql_pagination_and_providers_facets(seeded_client: TestClient) -> None:
    page1 = _data(seeded_client.get("/api/v1/entries", params={"page": 1, "page_size": 2}))
    page2 = _data(seeded_client.get("/api/v1/entries", params={"page": 2, "page_size": 2}))
    assert page1["total"] == 14 and len(page1["items"]) == 2
    assert page2["total"] == 14 and len(page2["items"]) == 2
    assert {item["slug"] for item in page1["items"]}.isdisjoint(
        {item["slug"] for item in page2["items"]}
    )

    filtered = _data(seeded_client.get("/api/v1/providers", params={"country": "ng"}))
    assert [item["id"] for item in filtered["items"]] == ["intertek", "cotecna"]
    # Facets remain unfiltered so filter dropdowns keep all available options.
    assert filtered["facets"]["countries"] == ["KE", "NG", "TZ", "UG"]


def test_home_avoids_duplicate_catalog_queries(seeded_client: TestClient, engine) -> None:
    from sqlalchemy import event

    statements: list[str] = []

    def _capture(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", _capture)
    try:
        res = seeded_client.get("/api/v1/home")
        assert res.status_code == 200
    finally:
        event.remove(engine, "before_cursor_execute", _capture)

    category_catalog_queries = [
        sql for sql in statements if "FROM categories" in sql and "ORDER BY" in sql
    ]
    path_queries = [sql for sql in statements if "FROM paths" in sql]
    country_queries = [sql for sql in statements if "FROM countries" in sql]
    assert len(category_catalog_queries) == 1
    assert len(path_queries) == 1
    assert len(country_queries) == 0


def test_country_filter_is_case_insensitive_for_entries_and_search(
    seeded_client: TestClient,
) -> None:
    upper_entries = _data(seeded_client.get("/api/v1/entries", params={"country": "KE"}))
    lower_entries = _data(seeded_client.get("/api/v1/entries", params={"country": "ke"}))
    assert upper_entries["total"] > 0
    assert [item["slug"] for item in lower_entries["items"]] == [
        item["slug"] for item in upper_entries["items"]
    ]

    upper_search = _data(
        seeded_client.get("/api/v1/search", params={"q": "PVoC", "country": "KE"})
    )
    lower_search = _data(
        seeded_client.get("/api/v1/search", params={"q": "PVoC", "country": "ke"})
    )
    assert upper_search["total"] > 0
    assert [hit["entry"]["slug"] for hit in lower_search["items"]] == [
        hit["entry"]["slug"] for hit in upper_search["items"]
    ]
