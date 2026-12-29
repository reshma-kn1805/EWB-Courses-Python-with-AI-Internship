"""AI Q&A endpoint powered by a local Llama model via Ollama."""

import json
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.models.ai_interaction import AIInteraction
from app.models.record import Record, utc_now
from app.schemas.ai import AskRequest, AskResponse, SourceRecordRef
from app.services.ollama import (
    OllamaClient,
    OllamaTimeoutError,
    OllamaUnavailableError,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ai", tags=["ai"])


def get_ollama_client(settings: Settings = Depends(get_settings)) -> OllamaClient:
    """Dependency factory for OllamaClient (easily overridden in tests)."""
    return OllamaClient(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        timeout_seconds=settings.ollama_timeout_seconds,
    )


def _to_source_refs(records: list[Record]) -> list[SourceRecordRef]:
    return [
        SourceRecordRef(
            id=record.id,
            type=record.type,  # type: ignore[arg-type]
            title=record.title,
            status=record.status,  # type: ignore[arg-type]
            due_date=record.due_date,
        )
        for record in records
    ]


@router.post("/ask", response_model=AskResponse)
async def ask_ai(
    payload: AskRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    ollama: OllamaClient = Depends(get_ollama_client),
) -> AskResponse:
    """Send a question with stored record context to local Ollama and persist Q&A."""
    records = list(
        db.scalars(select(Record).order_by(Record.id.desc()).limit(settings.fts_max_results)).all()
    )
    record_ids = [record.id for record in records]

    try:
        answer = await ollama.generate_answer(payload.question, records)
    except OllamaTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=str(exc),
        ) from exc
    except OllamaUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    interaction = AIInteraction(
        question=payload.question,
        answer=answer,
        model=ollama.model,
        record_ids_json=json.dumps(record_ids),
        matched_count=len(records),
        grounded=len(records) > 0,
        created_at=utc_now(),
    )
    db.add(interaction)
    db.commit()
    db.refresh(interaction)
    logger.info(
        "Answered AI question id=%s model=%s records=%s",
        interaction.id,
        interaction.model,
        record_ids,
    )
    return AskResponse(
        id=interaction.id,
        question=interaction.question,
        answer=interaction.answer,
        model=interaction.model,
        grounded=interaction.grounded,
        record_ids=record_ids,
        sources=_to_source_refs(records),
        created_at=interaction.created_at,
    )
