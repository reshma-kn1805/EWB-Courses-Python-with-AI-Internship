"""Pydantic schema for the GET /health endpoint."""

from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Health report covering API, SQLite database, Ollama, and model."""

    status: Literal["ok", "degraded"]
    api: Literal["ok"]
    database: Literal["ok", "error"]
    ollama: Literal["ok", "unreachable"]
    model: str
    model_status: Literal["available", "missing", "unknown"]
    details: dict[str, str] = Field(default_factory=dict)
