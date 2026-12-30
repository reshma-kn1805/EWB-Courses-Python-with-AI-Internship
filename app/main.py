"""FastAPI application entry point for CR Desk."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError

from app.config import Settings, get_settings
from app.database import init_db
from app.logging_config import configure_logging
from app.routers import ai, health, records
from app.services.demo_guard import DemoAIGuard
from app.services.ollama import OllamaTimeoutError, OllamaUnavailableError

logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "static"
WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Configure logging and initialize the database on startup."""
    settings: Settings = application.state.settings
    configure_logging(settings.log_level)
    init_db()
    logger.info(
        "Starting %s v%s (model=%s, ollama=%s, demo_mode=%s)",
        settings.app_name,
        settings.app_version,
        settings.ollama_model,
        settings.ollama_base_url,
        settings.demo_mode,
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


def _register_demo_read_only_middleware(application: FastAPI) -> None:
    """Block all write methods on /records and hide /ai/history in demo mode."""

    @application.middleware("http")
    async def enforce_demo_mode(request: Request, call_next):
        path = request.url.path
        if (path == "/records" or path.startswith("/records/")) and (
            request.method.upper() in WRITE_METHODS
        ):
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"detail": "Read-only demo mode: modifying records is disabled."},
            )
        if path == "/ai/history" or path.startswith("/ai/history/"):
            return JSONResponse(
                status_code=status.HTTP_404_NOT_FOUND,
                content={"detail": "History is disabled in read-only demo mode."},
            )
        return await call_next(request)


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


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = settings_override or get_settings()
    application = FastAPI(
        title=f"{settings.app_name} (Read-only demo)" if settings.demo_mode else settings.app_name,
        version=settings.app_version,
        description=(
            "Local AI assistant for class representatives and event organisers. "
            "Stores notices, tasks, and notes in SQLite and answers questions "
            "using a local Llama model via Ollama."
        ),
        lifespan=lifespan,
    )
    application.state.settings = settings
    application.state.demo_guard = DemoAIGuard(
        max_requests=settings.demo_rate_limit_requests,
        window_seconds=settings.demo_rate_limit_window_seconds,
    )
    if settings_override is not None:
        application.dependency_overrides[get_settings] = lambda: settings_override

    _register_exception_handlers(application)
    if settings.demo_mode:
        _register_demo_read_only_middleware(application)
    _register_security_headers(application)

    application.include_router(health.router)
    application.include_router(records.router)
    application.include_router(ai.router)
    if not settings.demo_mode:
        application.include_router(ai.history_router)

    application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @application.get("/", include_in_schema=False)
    def serve_index() -> HTMLResponse:
        """Serve the CR Desk single-page web interface."""
        html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        mode_flag = "true" if settings.demo_mode else "false"
        max_q_len = settings.demo_max_question_length if settings.demo_mode else 2000
        html = html.replace("__CRDESK_DEMO_MODE__", mode_flag)
        html = html.replace("__CRDESK_MAX_QUESTION_LEN__", str(max_q_len))
        if settings.demo_mode:
            html = html.replace("__CRDESK_BODY_CLASS__", "demo-mode")
        else:
            html = html.replace("__CRDESK_BODY_CLASS__", "")
        return HTMLResponse(content=html)

    return application


app = create_app()
