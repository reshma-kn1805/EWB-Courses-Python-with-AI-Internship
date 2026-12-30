"""Pydantic schema for the GET /health endpoint."""

from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Health report covering API, SQLite database, Ollama, model, and mode."""

    status: Literal["ok", "degraded"]
    api: Literal["ok"]
    database: Literal["ok", "error"]
    ollama: Literal["ok", "unreachable"]
    model: str
    model_status: Literal["available", "missing", "unknown"]
    demo_mode: bool = False
    max_question_length: int = 2000
    details: dict[str, str] = Field(default_factory=dict)
