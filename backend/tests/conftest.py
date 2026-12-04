"""Shared fixtures: every test gets its own SQLite file and real migrations."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

BACKEND_ROOT = Path(__file__).resolve().parents[1]
SEED = BACKEND_ROOT.parent / "content_seed"


def run_migrations(database_url: str) -> None:
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    previous = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = database_url
    try:
        command.upgrade(config, "head")
    finally:
        if previous is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous


@pytest.fixture()
def db_url(tmp_path: Path) -> str:
    return f"sqlite:///{tmp_path / 'test.sqlite3'}"


@pytest.fixture()
def engine(db_url: str, monkeypatch: pytest.MonkeyPatch):
    """Point the whole process at this test's own SQLite file.

    ``DATABASE_URL`` is overridden so the app, the CLI helpers and
    ``session_scope`` can never reach the development database.
    """
    from app.db import session as db_session

    monkeypatch.setenv("DATABASE_URL", db_url)
    db_session.reset_engine()
    run_migrations(db_url)
    engine = db_session.get_engine()
    yield engine
    db_session.reset_engine()


@pytest.fixture()
def settings(db_url: str):
    from app.core.config import Settings

    return Settings(database_url=db_url)


@pytest.fixture()
def session(engine) -> Session:
    from sqlalchemy.orm import sessionmaker

    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    with factory() as db_session:
        yield db_session
        db_session.rollback()


@pytest.fixture()
def seeded(engine) -> None:
    from app.db.session import session_scope
    from app.services.importer import import_content

    with session_scope() as session:
        import_content(session, SEED)


@pytest.fixture()
def app(engine, settings):
    from app.api import deps
    from app.main import create_app
    from app.core.clock import FixedClock

    application = create_app()
    application.dependency_overrides[deps.get_settings_dep] = lambda: settings
    application.dependency_overrides[deps.get_clock] = lambda: FixedClock(date(2026, 11, 30))
    return application


@pytest.fixture()
def client(app) -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def seeded_client(seeded, client) -> TestClient:
    return client
