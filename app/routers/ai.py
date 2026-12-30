"""AI Q&A endpoint with grounded SQLite FTS5 + due-date search and Q&A history."""

import json
import logging
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.models.ai_interaction import AIInteraction
from app.models.record import Record, utc_now
from app.schemas.ai import AskRequest, AskResponse, SourceRecordRef
from app.services.demo_guard import DemoAIGuard, DemoRateLimitError
from app.services.ollama import NOT_FROM_RECORDS_PREFIX, OllamaClient
from app.services.search import NO_MATCH_ANSWER, get_today_ist, search_records_fts

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ai", tags=["ai"])
history_router = APIRouter(prefix="/ai", tags=["ai"])


def get_ollama_client(settings: Settings = Depends(get_settings)) -> OllamaClient:
    """Dependency factory for OllamaClient (easily overridden in tests)."""
    return OllamaClient(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        timeout_seconds=settings.ollama_timeout_seconds,
    )


def get_today() -> date:
    """Dependency returning today's date in Asia/Kolkata (overridable in tests)."""
    return get_today_ist()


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
    return [item for item in parsed if isinstance(item, int)]


async def _run_ask(
    payload: AskRequest,
    db: Session,
    settings: Settings,
    ollama: OllamaClient,
    today: date,
) -> AskResponse:
    matched_records = search_records_fts(
        db,
        payload.question,
        limit=settings.fts_max_results,
        today=today,
    )
    record_ids = [record.id for record in matched_records]

    if not matched_records:
        if settings.demo_mode:
            # Demo instance keeps its original no-match reply without calling Ollama.
            answer = NO_MATCH_ANSWER
            grounded = False
        else:
            # Always send questions to Llama; clearly label ungrounded general replies.
            raw_answer = await ollama.generate_answer(payload.question, [], today=today)
            if "not from your records" in raw_answer.lower():
                answer = raw_answer
            else:
                answer = f"{NOT_FROM_RECORDS_PREFIX}{raw_answer}"
            grounded = False
    else:
        # OllamaTimeoutError -> 504 and OllamaUnavailableError -> 503 via app handlers.
        answer = await ollama.generate_answer(payload.question, matched_records, today=today)
        grounded = True

    if settings.demo_mode:
        # Do not persist public demo visitor questions to the database.
        logger.info(
            "Answered demo AI question grounded=%s record_ids=%s",
            grounded,
            record_ids,
        )
        return AskResponse(
            id=0,
            question=payload.question,
            answer=answer,
            model=ollama.model,
            grounded=grounded,
            record_ids=record_ids,
            sources=_to_source_refs(matched_records),
            created_at=utc_now(),
        )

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


@router.post("/ask", response_model=AskResponse)
async def ask_ai(
    payload: AskRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    ollama: OllamaClient = Depends(get_ollama_client),
    today: date = Depends(get_today),
) -> AskResponse:
    """Answer a question grounded in FTS5 and due-date matched records."""
    if not settings.demo_mode:
        return await _run_ask(payload, db, settings, ollama, today)

    if len(payload.question) > settings.demo_max_question_length:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Demo question must be at most {settings.demo_max_question_length} characters."
            ),
        )

    guard: DemoAIGuard = request.app.state.demo_guard
    try:
        guard.check_rate_limit()
        slot = guard.try_acquire_slot()
        async with slot:
            return await _run_ask(payload, db, settings, ollama, today)
    except DemoRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc


@history_router.get("/history", response_model=list[AskResponse])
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
