from collections.abc import Generator
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies import get_db_session
from app.core.config import Settings
from app.db.base import Base
from app.main import create_app


@pytest.fixture()
def db_session_factory(tmp_path: Path) -> Generator[sessionmaker[Session], None, None]:
    database_path = tmp_path / "test.db"
    engine = create_engine(
        f"sqlite:///{database_path}",
        future=True,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)

    factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        class_=Session,
    )

    yield factory

    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture()
def app(db_session_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch):
    settings = Settings(
        database_url="sqlite:///./unused.db",
        log_json=False,
        rate_limit_max_requests=3,
        rate_limit_window_seconds=60,
    )
    application = create_app(settings=settings)

    def override_get_db_session() -> Generator[Session, None, None]:
        with db_session_factory() as session:
            yield session

    application.dependency_overrides[get_db_session] = override_get_db_session
    monkeypatch.setattr(
        "app.api.routes.bookings.enqueue_booking_confirmation",
        lambda booking_id: SimpleNamespace(id=f"task-{booking_id}"),
    )
    return application


@pytest.fixture()
def client(app) -> Generator[TestClient, None, None]:
    with TestClient(app) as test_client:
        yield test_client

