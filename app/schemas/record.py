"""Pydantic schemas and validation rules for CR Desk records."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

RecordType = Literal["notice", "task", "note"]
RecordStatus = Literal["pending", "in_progress", "done", "active", "archived"]

DEFAULT_STATUS_BY_TYPE: dict[str, RecordStatus] = {
    "notice": "active",
    "task": "pending",
    "note": "active",
}


def _validate_due_date_value(value: str | None) -> str | None:
    """Validate optional ISO date (YYYY-MM-DD) or ISO datetime string."""
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    try:
        if "T" in cleaned or " " in cleaned:
            datetime.fromisoformat(cleaned)
        else:
            date.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(
            "due_date must be a valid ISO date (YYYY-MM-DD) or datetime (YYYY-MM-DDTHH:MM)"
        ) from exc
    if len(cleaned) > 32:
        raise ValueError("due_date must be at most 32 characters")
    return cleaned


class RecordCreate(BaseModel):
    """Payload to create a new notice, task, or note."""

    type: RecordType
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=10000)
    due_date: str | None = None
    status: RecordStatus | None = None

    @field_validator("title", "content")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank or whitespace only")
        return cleaned

    @field_validator("due_date")
    @classmethod
    def check_due_date(cls, value: str | None) -> str | None:
        return _validate_due_date_value(value)

    @model_validator(mode="after")
    def set_default_status(self) -> "RecordCreate":
        if self.status is None:
            self.status = DEFAULT_STATUS_BY_TYPE[self.type]
        return self


class RecordUpdate(BaseModel):
    """Payload to update an existing notice, task, or note."""

    type: RecordType | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    content: str | None = Field(default=None, min_length=1, max_length=10000)
    due_date: str | None = None
    status: RecordStatus | None = None

    @field_validator("title", "content")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank or whitespace only")
        return cleaned

    @field_validator("due_date")
    @classmethod
    def check_due_date(cls, value: str | None) -> str | None:
        return _validate_due_date_value(value)

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "RecordUpdate":
        for field_name in ("type", "title", "content", "status"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class RecordRead(BaseModel):
    """Serialized representation of a stored record."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    type: RecordType
    title: str
    content: str
    due_date: str | None
    status: RecordStatus
    created_at: datetime
    updated_at: datetime
