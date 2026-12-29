"""FastAPI application entry point for CR Desk."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import get_settings
from app.database import init_db
from app.logging_config import configure_logging
from app.routers import ai, records

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Configure logging and initialize the database on startup."""
    settings = get_settings()
    configure_logging(settings.log_level)
    init_db()
    logger.info(
        "Starting %s v%s (model=%s, ollama=%s)",
        settings.app_name,
        settings.app_version,
        settings.ollama_model,
        settings.ollama_base_url,
    )
    yield
    logger.info("Shutting down %s", settings.app_name)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Local AI assistant for class representatives and event organisers. "
            "Stores notices, tasks, and notes in SQLite and answers questions "
            "using a local Llama model via Ollama."
        ),
        lifespan=lifespan,
    )
    application.include_router(records.router)
    application.include_router(ai.router)
    return application


app = create_app()
