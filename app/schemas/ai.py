"""Pydantic schemas for AI question answering and history."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas.record import RecordStatus, RecordType


class AskRequest(BaseModel):
    """Request payload for POST /ai/ask."""

    question: str = Field(min_length=1, max_length=2000)

    @field_validator("question")
    @classmethod
    def strip_question(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("question must not be blank or whitespace only")
        return cleaned


class SourceRecordRef(BaseModel):
    """Compact metadata describing a record used to ground an AI answer."""

    id: int
    type: RecordType
    title: str
    status: RecordStatus
    due_date: str | None


class AskResponse(BaseModel):
    """Response payload for POST /ai/ask and GET /ai/history items."""

    id: int
    question: str
    answer: str
    model: str
    grounded: bool
    record_ids: list[int]
    sources: list[SourceRecordRef] = Field(default_factory=list)
    created_at: datetime
