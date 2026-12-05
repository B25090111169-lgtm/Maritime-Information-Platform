"""Submissions: validation, HTTPS-only sources, size limit, rate limit, CLI."""

from __future__ import annotations

import os

from fastapi.testclient import TestClient

from app.cli import main as cli_main
from app.db.session import session_scope
from app.models import Submission


def _post(client: TestClient, **payload):
    return client.post("/api/v1/submissions", json=payload)


def test_correction_is_stored_as_pending(seeded_client: TestClient) -> None:
    response = _post(
        seeded_client,
        type="correction",
        entry_slug="kenya-pvoc-building-materials",
        description="第 2 步的授权机构列表链接需要更新。",
        suggestion="建议改为 KEBS 当前授权机构页面。",
        source_url="https://www.kebs.org/pre-export-verification-of-conformity/",
        contact="leo@example.com",
    )
    assert response.status_code == 201
    data = response.json()["data"]
    assert set(data) == {"id", "status", "created_at"}
    assert data["status"] == "pending"

    with session_scope() as session:
        row = session.get(Submission, data["id"])
        assert row is not None
        assert row.status == "pending"
        assert row.entry_slug == "kenya-pvoc-building-materials"


def test_submission_never_becomes_content(seeded_client: TestClient) -> None:
    _post(
        seeded_client,
        type="entry",
        description="建议新增埃塞俄比亚建材准入条目。",
    )
    assert seeded_client.get("/api/v1/stats").json()["data"]["public_entry_count"] == 14
    assert seeded_client.get("/api/v1/search", params={"q": "埃塞俄比亚"}).json()["data"][
        "total"
    ] == 0
    home = seeded_client.get("/api/v1/home").json()["data"]
    assert len(home["latest_entries"]) == 5


def test_missing_description_is_422_with_field(seeded_client: TestClient) -> None:
    response = _post(seeded_client, type="correction", entry_slug="kenya-customs-clearance")
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert "description" in body["error"]["fields"]


def test_correction_requires_public_entry(seeded_client: TestClient) -> None:
    missing = _post(seeded_client, type="correction", description="缺少条目。")
    assert missing.status_code == 422
    assert "entry_slug" in missing.json()["error"]["fields"]

    unknown = _post(
        seeded_client,
        type="correction",
        entry_slug="not-public",
        description="引用不存在的条目。",
    )
    assert unknown.status_code == 422
    assert "entry_slug" in unknown.json()["error"]["fields"]


def test_non_https_source_is_rejected(seeded_client: TestClient) -> None:
    for url in (
        "http://example.com/a",
        "javascript:alert(1)",
        "https://user:pass@example.com/a",
        "https:///missing-host",
    ):
        response = _post(
            seeded_client,
            type="entry",
            description="来源链接校验。",
            source_url=url,
        )
        assert response.status_code == 422, url
        assert "source_url" in response.json()["error"]["fields"]


def test_oversized_description_is_rejected(seeded_client: TestClient) -> None:
    response = _post(seeded_client, type="entry", description="长" * 4001)
    assert response.status_code == 422
    assert "description" in response.json()["error"]["fields"]


def test_rate_limit_returns_429(seeded_client: TestClient, app) -> None:
    app.state.rate_limiter.reset()
    codes = [
        _post(seeded_client, type="entry", description=f"第 {index} 条提交。").status_code
        for index in range(7)
    ]
    assert codes[:5] == [201] * 5
    assert codes[5:] == [429, 429]
    body = _post(seeded_client, type="entry", description="再来一条。").json()
    assert body["error"]["code"] == "RATE_LIMITED"


def test_cli_lists_and_marks_submissions(seeded_client: TestClient, capsys, db_url: str) -> None:
    created = _post(
        seeded_client,
        type="correction",
        entry_slug="kenya-customs-clearance",
        description="CLI 可见性测试。",
    ).json()["data"]

    os.environ["DATABASE_URL"] = db_url
    assert cli_main(["submissions", "list", "--status", "pending"]) == 0
    listed = capsys.readouterr().out
    assert created["id"] in listed

    assert cli_main(["submissions", "mark", created["id"], "--status", "accepted"]) == 0
    capsys.readouterr()
    with session_scope() as session:
        assert session.get(Submission, created["id"]).status == "accepted"

    # accepting a submission must not publish anything
    assert seeded_client.get("/api/v1/stats").json()["data"]["public_entry_count"] == 14


def test_public_api_has_no_submission_read_surface(seeded_client: TestClient) -> None:
    created = _post(
        seeded_client, type="entry", description="公开端不应可读。"
    ).json()["data"]
    assert seeded_client.get("/api/v1/submissions").status_code in (404, 405)
    assert seeded_client.get(f"/api/v1/submissions/{created['id']}").status_code in (404, 405)


def test_request_body_over_32_kib_is_413(seeded_client: TestClient, app) -> None:
    app.state.rate_limiter.reset()
    huge = {"type": "entry", "description": "长" * 20000}
    response = seeded_client.post("/api/v1/submissions", json=huge)
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_non_string_submission_fields_return_422(seeded_client: TestClient, app) -> None:
    app.state.rate_limiter.reset()
    response = seeded_client.post(
        "/api/v1/submissions",
        json={"type": "entry", "description": 12345, "source_url": ["https://example.com"]},
    )
    assert response.status_code == 422
    fields = response.json()["error"]["fields"]
    assert "description" in fields
    assert "source_url" in fields
    assert response.headers["cache-control"] == "no-store"


def test_streamed_oversized_body_without_content_length_is_413(seeded_client: TestClient, app) -> None:
    app.state.rate_limiter.reset()

    def chunks():
        yield b'{"type":"entry","description":"'
        for _ in range(40):
            yield b"a" * 1024
        yield b'"}'

    response = seeded_client.post(
        "/api/v1/submissions",
        content=chunks(),
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
