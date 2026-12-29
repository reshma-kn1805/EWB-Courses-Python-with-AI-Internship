"""Shared pytest fixtures using an isolated SQLite DB and mocked Ollama client."""

from collections.abc import Generator
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

import app.main as app_main
from app.database import create_db_engine, get_db, init_db
from app.models.record import Record
from app.routers.ai import get_ollama_client
from app.services.ollama import OllamaClient


class FakeOllamaClient(OllamaClient):
    """Controllable mock for OllamaClient so tests never require a running LLM."""

    def __init__(self, model: str = "llama3.2:3b") -> None:
        super().__init__(base_url="http://127.0.0.1:11434", model=model, timeout_seconds=5.0)
        self.calls: list[tuple[str, list[int]]] = []
        self.today_values: list[date | None] = []
        self.next_answer: str = "Mocked grounded answer [#1]."
        self.next_error: Exception | None = None
        self.health_result: dict[str, Any] = {
            "reachable": True,
            "model_available": True,
            "model": model,
            "error": None,
        }

    async def generate_answer(  # type: ignore[override]
        self,
        question: str,
        records: list[Record],
        today: date | None = None,
    ) -> str:
        self.calls.append((question, [r.id for r in records]))
        self.today_values.append(today)
        if self.next_error is not None:
            raise self.next_error
        return self.next_answer

    async def check_health(self, probe_timeout: float = 3.0) -> dict[str, Any]:
        return dict(self.health_result)


@pytest.fixture()
def fake_ollama() -> FakeOllamaClient:
    return FakeOllamaClient()


@pytest.fixture()
def db_session(tmp_path: Path) -> Generator[Session, None, None]:
    db_path = tmp_path / "test_crdesk.db"
    test_engine = create_db_engine(f"sqlite:///{db_path}")
    init_db(test_engine)
    TestingSession = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        test_engine.dispose()


@pytest.fixture()
def client(
    db_session: Session,
    fake_ollama: FakeOllamaClient,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[TestClient, None, None]:
    # Prevent app lifespan from creating a stray crdesk.db in the repo root.
    monkeypatch.setattr(app_main, "init_db", lambda: None)

    test_app = app_main.create_app()

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    def override_get_ollama() -> FakeOllamaClient:
        return fake_ollama

    test_app.dependency_overrides[get_db] = override_get_db
    test_app.dependency_overrides[get_ollama_client] = override_get_ollama

    with TestClient(test_app) as test_client:
        yield test_client
