"""AI Q&A endpoint with grounded SQLite FTS5 search and Q&A history."""

import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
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
from app.services.search import NO_MATCH_ANSWER, search_records_fts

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


def _parse_record_ids(record_ids_json: str) -> list[int]:
    try:
        parsed = json.loads(record_ids_json)
    except (ValueError, TypeError):
        return []
    if not isinstance(parsed, list):
        return []
    result: list[int] = []
    for item in parsed:
        if isinstance(item, int):
            result.append(item)
    return result


@router.post("/ask", response_model=AskResponse)
async def ask_ai(
    payload: AskRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    ollama: OllamaClient = Depends(get_ollama_client),
) -> AskResponse:
    """Answer a question strictly grounded in FTS5-matched records, and save history."""
    matched_records = search_records_fts(
        db,
        payload.question,
        limit=settings.fts_max_results,
    )
    record_ids = [record.id for record in matched_records]

    if not matched_records:
        answer = NO_MATCH_ANSWER
        grounded = False
    else:
        try:
            answer = await ollama.generate_answer(payload.question, matched_records)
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
        grounded = True

    interaction = AIInteraction(
        question=payload.question,
        answer=answer,
        model=ollama.model,
        record_ids_json=json.dumps(record_ids),
        matched_count=len(matched_records),
        grounded=grounded,
        created_at=utc_now(),
    )
    db.add(interaction)
    db.commit()
    db.refresh(interaction)
    logger.info(
        "Saved AI interaction id=%s grounded=%s record_ids=%s",
        interaction.id,
        grounded,
        record_ids,
    )
    return AskResponse(
        id=interaction.id,
        question=interaction.question,
        answer=interaction.answer,
        model=interaction.model,
        grounded=interaction.grounded,
        record_ids=record_ids,
        sources=_to_source_refs(matched_records),
        created_at=interaction.created_at,
    )


@router.get("/history", response_model=list[AskResponse])
def get_ai_history(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[AskResponse]:
    """Return past AI questions, answers, and the record IDs cited."""
    interactions = list(
        db.scalars(
            select(AIInteraction)
            .order_by(AIInteraction.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )

    all_ids: set[int] = set()
    parsed_ids_map: dict[int, list[int]] = {}
    for item in interactions:
        ids = _parse_record_ids(item.record_ids_json)
        parsed_ids_map[item.id] = ids
        all_ids.update(ids)

    records_by_id: dict[int, Record] = {}
    if all_ids:
        records_by_id = {
            rec.id: rec
            for rec in db.scalars(select(Record).where(Record.id.in_(all_ids))).all()
        }

    response: list[AskResponse] = []
    for item in interactions:
        ids = parsed_ids_map[item.id]
        sources = _to_source_refs([records_by_id[rid] for rid in ids if rid in records_by_id])
        response.append(
            AskResponse(
                id=item.id,
                question=item.question,
                answer=item.answer,
                model=item.model,
                grounded=item.grounded,
                record_ids=ids,
                sources=sources,
                created_at=item.created_at,
            )
        )
    return response
