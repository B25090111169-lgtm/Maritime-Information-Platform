"""Search: tokenisation, literal wildcards, ranking, excerpts, filters."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _search(client: TestClient, **params) -> dict:
    response = client.get("/api/v1/search", params=params)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _slugs(data: dict) -> list[str]:
    return [hit["entry"]["slug"] for hit in data["items"]]


def test_case_insensitive_latin_query(seeded_client: TestClient) -> None:
    upper = _search(seeded_client, q="PVoC")
    lower = _search(seeded_client, q="pvoc")
    assert _slugs(upper) == _slugs(lower)
    assert upper["total"] >= 4
    assert "kenya-pvoc-building-materials" in _slugs(upper)


def test_title_hits_rank_above_body_only_hits(seeded_client: TestClient) -> None:
    data = _search(seeded_client, q="PVoC")
    titled = [slug for slug in _slugs(data) if "pvoc" in slug]
    assert _slugs(data)[: len(titled)] == titled


def test_contiguous_chinese_phrase_matches_as_substring(seeded_client: TestClient) -> None:
    data = _search(seeded_client, q="装运前检验")
    assert data["total"] >= 1
    for hit in data["items"]:
        assert hit["excerpt"]


def test_tokens_are_and_combined_across_fields(seeded_client: TestClient) -> None:
    both = _search(seeded_client, q="肯尼亚 清关")
    assert "kenya-customs-clearance" in _slugs(both)
    impossible = _search(seeded_client, q="肯尼亚 不存在的词汇xyz")
    assert impossible["items"] == [] and impossible["total"] == 0


def test_body_step_and_quote_only_terms_are_findable(seeded_client: TestClient) -> None:
    # SONCAP appears in the Nigeria entry body, steps and cited quotes.
    data = _search(seeded_client, q="Form M")
    assert "nigeria-soncap-building-materials" in _slugs(data)
    quote_only = _search(seeded_client, q="conformity assessment")
    assert quote_only["total"] >= 1


def test_wildcards_are_literal(seeded_client: TestClient) -> None:
    # `%` and `_` must behave as characters, never as LIKE wildcards: a single
    # `%` only matches the entries whose text really contains a percent sign.
    percent = _search(seeded_client, q="%")
    assert 0 < percent["total"] < 6
    assert "uganda-pvoc-building-materials" in _slugs(percent)

    underscore = _search(seeded_client, q="_")
    assert _slugs(underscore) == ["kenya-customs-clearance"]

    # Patterns that would match everything if wildcards were active.
    for query in ("100%", "a_b", "%%", "%_%"):
        data = _search(seeded_client, q=query)
        assert data["total"] == 0, query


def test_blank_query_returns_empty_with_facets(seeded_client: TestClient) -> None:
    data = _search(seeded_client, q="   ")
    assert data["items"] == [] and data["total"] == 0
    assert data["facets"]["countries"] == ["AO", "CV", "GH", "GW", "KE", "MZ", "NG", "ST", "TZ", "UG", "ZA"]


def test_overlong_query_is_422(seeded_client: TestClient) -> None:
    response = seeded_client.get("/api/v1/search", params={"q": "认证" * 100})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"

    too_many_tokens = seeded_client.get(
        "/api/v1/search", params={"q": " ".join(str(index) for index in range(20))}
    )
    assert too_many_tokens.status_code == 422


def test_excerpt_is_structured_not_html(seeded_client: TestClient) -> None:
    data = _search(seeded_client, q="CoC")
    assert data["items"], "expected at least one hit"
    for hit in data["items"]:
        assert isinstance(hit["excerpt"], list)
        for segment in hit["excerpt"]:
            assert set(segment) == {"text", "matched"}
            assert "<" not in segment["text"] and "&lt;" not in segment["text"]
        assert any(segment["matched"] for segment in hit["excerpt"])


def test_search_filters_and_pagination(seeded_client: TestClient) -> None:
    # Both Kenyan entries mention PVoC; the one with it in the title ranks first.
    filtered = _search(seeded_client, q="PVoC", country="KE")
    assert _slugs(filtered)[0] == "kenya-pvoc-building-materials"
    assert set(_slugs(filtered)) == {
        "kenya-pvoc-building-materials",
        "kenya-customs-clearance",
    }

    paged = _search(seeded_client, q="PVoC", page_size=1)
    assert len(paged["items"]) == 1 and paged["total"] >= 4
    second = _search(seeded_client, q="PVoC", page_size=1, page=2)
    assert _slugs(second) != _slugs(paged)

    beyond = _search(seeded_client, q="PVoC", page_size=1, page=99)
    assert beyond["items"] == [] and beyond["total"] == paged["total"]


def test_search_respects_updated_window(seeded_client: TestClient) -> None:
    recent = _search(seeded_client, q="PVoC", updated="30")
    assert recent["total"] >= 1
    all_time = _search(seeded_client, q="PVoC", updated="all")
    assert all_time["total"] >= recent["total"]


def test_unknown_category_scope_is_404(seeded_client: TestClient) -> None:
    response = seeded_client.get("/api/v1/search", params={"q": "PVoC", "category": "ghost"})
    assert response.status_code == 404
