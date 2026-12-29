"""FastAPI application entry point for CR Desk."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError

from app.config import get_settings
from app.database import init_db
from app.logging_config import configure_logging
from app.routers import ai, health, records
from app.services.ollama import OllamaTimeoutError, OllamaUnavailableError

logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "static"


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


def _register_exception_handlers(application: FastAPI) -> None:
    """Map domain and database errors to clear, safe HTTP responses."""

    @application.exception_handler(OllamaUnavailableError)
    async def handle_ollama_unavailable(
        _request: Request, exc: OllamaUnavailableError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": str(exc)},
        )

    @application.exception_handler(OllamaTimeoutError)
    async def handle_ollama_timeout(
        _request: Request, exc: OllamaTimeoutError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            content={"detail": str(exc)},
        )

    @application.exception_handler(SQLAlchemyError)
    async def handle_db_error(_request: Request, exc: SQLAlchemyError) -> JSONResponse:
        logger.exception("Unhandled database error: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "A database error occurred."},
        )


def _register_security_headers(application: FastAPI) -> None:
    """Attach safe security headers to responses."""

    @application.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path == "/" or request.url.path.startswith("/static"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self'; style-src 'self'; "
                "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
                "base-uri 'self'; frame-ancestors 'none'"
            )
        return response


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
    _register_exception_handlers(application)
    _register_security_headers(application)

    application.include_router(health.router)
    application.include_router(records.router)
    application.include_router(ai.router)

    application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @application.get("/", include_in_schema=False)
    def serve_index() -> FileResponse:
        """Serve the CR Desk single-page web interface."""
        return FileResponse(STATIC_DIR / "index.html")

    return application


app = create_app()
