"""Health check endpoint reporting API, database, Ollama, model, and mode."""

import logging

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.routers.ai import get_ollama_client
from app.schemas.health import HealthResponse
from app.services.ollama import OllamaClient

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    ollama: OllamaClient = Depends(get_ollama_client),
) -> HealthResponse:
    """Return status for the API, SQLite + FTS5 database, Ollama, and configured model."""
    details: dict[str, str] = {}

    db_status = "ok"
    try:
        db.execute(text("SELECT 1"))
        db.execute(text("SELECT 1 FROM records_fts LIMIT 1"))
    except SQLAlchemyError as exc:
        db_status = "error"
        details["database"] = f"Database check failed: {type(exc).__name__}"
        logger.error("Health check database failure: %s", exc)

    probe = await ollama.check_health()
    if probe["reachable"]:
        ollama_status = "ok"
        model_status = "available" if probe["model_available"] else "missing"
        if probe["error"]:
            details["model"] = str(probe["error"])
    else:
        ollama_status = "unreachable"
        model_status = "unknown"
        if probe["error"]:
            details["ollama"] = str(probe["error"])

    overall = (
        "ok"
        if db_status == "ok" and ollama_status == "ok" and model_status == "available"
        else "degraded"
    )
    max_q_len = settings.demo_max_question_length if settings.demo_mode else 2000
    return HealthResponse(
        status=overall,  # type: ignore[arg-type]
        api="ok",
        database=db_status,  # type: ignore[arg-type]
        ollama=ollama_status,  # type: ignore[arg-type]
        model=settings.ollama_model,
        model_status=model_status,  # type: ignore[arg-type]
        demo_mode=settings.demo_mode,
        max_question_length=max_q_len,
        details=details,
    )
