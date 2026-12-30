"""Tests for read-only DEMO_MODE enforcement, rate limits, concurrency lock, and seeding."""

import asyncio
from collections.abc import Generator
from datetime import date
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

import app.main as app_main
from app.config import Settings
from app.database import create_db_engine, get_db, init_db
from app.demo_seed import seed_demo_database
from app.models.ai_interaction import AIInteraction
from app.models.record import Record
from app.routers.ai import get_ollama_client, get_today
from tests.conftest import FakeOllamaClient

FIXED_TODAY = date(2026, 12, 30)


class SlowFakeOllamaClient(FakeOllamaClient):
    """Fake Ollama client controllable via asyncio Events to test concurrency lock."""

    def __init__(self) -> None:
        super().__init__()
        self.started = asyncio.Event()
        self.release = asyncio.Event()

    async def generate_answer(  # type: ignore[override]
        self,
        question: str,
        records: list[Record],
        today: date | None = None,
    ) -> str:
        self.calls.append((question, [r.id for r in records]))
        self.started.set()
        await self.release.wait()
        return "Slow demo answer [#1]."


def _build_demo_app(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    fake_ollama: FakeOllamaClient,
    *,
    max_question_length: int = 300,
    rate_limit_requests: int = 10,
    rate_limit_window_seconds: int = 60,
):
    db_path = tmp_path / "demo_test.db"
    db_url = f"sqlite:///{db_path}"
    seed_demo_database(db_url)
    # Seeding a second time must be idempotent.
    assert seed_demo_database(db_url) == 0

    test_engine = create_db_engine(db_url)
    init_db(test_engine)
    TestingSession = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    session = TestingSession()

    settings = Settings(
        database_url=db_url,
        demo_mode=True,
        demo_max_question_length=max_question_length,
        demo_rate_limit_requests=rate_limit_requests,
        demo_rate_limit_window_seconds=rate_limit_window_seconds,
    )
    monkeypatch.setattr(app_main, "init_db", lambda: None)
    demo_app = app_main.create_app(settings_override=settings)

    def override_get_db() -> Generator[Session, None, None]:
        yield session

    demo_app.dependency_overrides[get_db] = override_get_db
    demo_app.dependency_overrides[get_ollama_client] = lambda: fake_ollama
    demo_app.dependency_overrides[get_today] = lambda: FIXED_TODAY
    return demo_app, session, test_engine


def test_demo_seed_refuses_real_db() -> None:
    with pytest.raises(RuntimeError, match="crdesk.db"):
        seed_demo_database("sqlite:///./crdesk.db")


def test_demo_mode_blocks_writes_hides_history_and_serves_demo_ui(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_ollama = FakeOllamaClient()
    fake_ollama.next_answer = "DBMS exam is in Seminar Hall 204 [#1]."
    demo_app, session, test_engine = _build_demo_app(tmp_path, monkeypatch, fake_ollama)

    try:
        with TestClient(demo_app) as client:
            # Health reports demo_mode=True
            health = client.get("/health")
            assert health.status_code == 200
            assert health.json()["demo_mode"] is True
            assert health.json()["max_question_length"] == 300

            # Reading fictional records works
            recs = client.get("/records")
            assert recs.status_code == 200
            assert len(recs.json()) == 5
            first_id = recs.json()[-1]["id"]
            assert client.get(f"/records/{first_id}").status_code == 200
            assert client.get("/records?type=task&status=pending").status_code == 200

            # Every write method on /records returns 403
            assert (
                client.post(
                    "/records",
                    json={"type": "note", "title": "Hack", "content": "Blocked"},
                ).status_code
                == 403
            )
            assert client.put(f"/records/{first_id}", json={"status": "done"}).status_code == 403
            assert client.patch(f"/records/{first_id}", json={"status": "done"}).status_code == 403
            assert client.delete(f"/records/{first_id}").status_code == 403

            # History is hidden (404 and omitted from OpenAPI)
            assert client.get("/ai/history").status_code == 404
            assert "/ai/history" not in demo_app.openapi()["paths"]

            # Web UI marks demo mode on first render and hides write/history controls
            page = client.get("/")
            assert page.status_code == 200
            assert 'content="true"' in page.text
            assert "Read-only demo" in page.text
            assert 'class="demo-mode"' in page.text
            assert 'id="add-record-card" class="card write-only"' in page.text
            assert 'id="history-card" class="card write-only"' in page.text

            # /ai/ask works within length limit and does NOT persist visitor questions
            ask = client.post("/ai/ask", json={"question": "Where is the DBMS exam?"})
            assert ask.status_code == 200
            assert ask.json()["grounded"] is True
            assert ask.json()["id"] == 0
            assert session.scalar(select(func.count(AIInteraction.id))) == 0

            # Demo mode keeps its no-match refusal WITHOUT calling Ollama
            calls_before = len(fake_ollama.calls)
            nomatch = client.post("/ai/ask", json={"question": "What is the bus route to Mars?"})
            assert nomatch.status_code == 200
            assert nomatch.json()["grounded"] is False
            assert "couldn't find" in nomatch.json()["answer"].lower()
            assert len(fake_ollama.calls) == calls_before

            # Over-length question rejected with 422
            too_long = client.post("/ai/ask", json={"question": "x" * 301})
            assert too_long.status_code == 422
            assert "300" in too_long.json()["detail"]
    finally:
        session.close()
        test_engine.dispose()


def test_demo_mode_global_rate_limit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_ollama = FakeOllamaClient()
    fake_ollama.next_answer = "Answer [#1]."
    demo_app, session, test_engine = _build_demo_app(
        tmp_path,
        monkeypatch,
        fake_ollama,
        rate_limit_requests=2,
        rate_limit_window_seconds=60,
    )
    try:
        with TestClient(demo_app) as client:
            assert client.post("/ai/ask", json={"question": "DBMS exam?"}).status_code == 200
            assert client.post("/ai/ask", json={"question": "Tech Fest?"}).status_code == 200
            blocked = client.post("/ai/ask", json={"question": "Freshers?"})
            assert blocked.status_code == 429
            assert "Retry-After" in blocked.headers
            assert "rate limit" in blocked.json()["detail"].lower()
    finally:
        session.close()
        test_engine.dispose()


def test_demo_mode_allows_only_one_ai_request_at_a_time(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    slow_ollama = SlowFakeOllamaClient()
    demo_app, session, test_engine = _build_demo_app(
        tmp_path,
        monkeypatch,
        slow_ollama,
        rate_limit_requests=10,
        rate_limit_window_seconds=60,
    )

    async def _run() -> None:
        transport = httpx.ASGITransport(app=demo_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
            first_task = asyncio.create_task(
                ac.post("/ai/ask", json={"question": "Where is the DBMS exam?"})
            )
            await asyncio.wait_for(slow_ollama.started.wait(), timeout=5.0)
            second_resp = await ac.post("/ai/ask", json={"question": "Any upcoming deadlines?"})
            assert second_resp.status_code == 429
            assert "currently running" in second_resp.json()["detail"].lower()
            slow_ollama.release.set()
            first_resp = await first_task
            assert first_resp.status_code == 200

    try:
        asyncio.run(_run())
    finally:
        session.close()
        test_engine.dispose()
