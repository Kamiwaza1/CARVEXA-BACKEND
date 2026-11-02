import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import Settings, get_settings
from app.core.dto import ErrorResponse
from app.core.exceptions import AppError, ModelUnavailableError
from app.domains.catalog.controller import router as catalog_router
from app.domains.health.controller import router as health_router
from app.domains.history.controller import router as history_router
from app.domains.listing.controller import router as listing_router
from app.domains.pricing.controller import router as pricing_router
from app.infrastructure.database import (
    Base,
    add_missing_columns,
    enable_session_rls,
    make_engine,
    make_session_factory,
)
from app.infrastructure.model_store import load_model_artifact

logger = logging.getLogger("carprice")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Load the model once. If it's missing the API still starts and reports
        # "degraded" on /health, and model endpoints answer 503.
        try:
            app.state.artifact = load_model_artifact(settings.model_path)
            logger.info("Loaded model %s", app.state.artifact.version)
        except ModelUnavailableError as exc:
            app.state.artifact = None
            logger.warning("%s", exc.message)

        # Same graceful-degradation shape for the database: if it can't be reached, the API
        # still starts. /history answers 503; pricing/estimate just stops logging history
        # (see get_optional_history_service) instead of failing the actual price estimate.
        try:
            engine = make_engine(settings.database_url)
            Base.metadata.create_all(engine)  # no migrations yet, see infrastructure/database.py
            add_missing_columns(engine)
            enable_session_rls(engine, "estimate_history")  # Postgres only
            app.state.session_factory = make_session_factory(engine)
            logger.info("Connected database %s", settings.database_url)
        except Exception:
            app.state.session_factory = None
            logger.exception("Failed to set up database %s", settings.database_url)

        yield

    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,  # the browser must send/receive the session cookie
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppError)
    async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
        body = ErrorResponse(code=exc.code, message=exc.message)
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    api = APIRouter(prefix=settings.api_prefix)
    api.include_router(pricing_router)
    api.include_router(catalog_router)
    api.include_router(history_router)
    api.include_router(listing_router)
    app.include_router(api)
    app.include_router(health_router)
    return app


app = create_app()
