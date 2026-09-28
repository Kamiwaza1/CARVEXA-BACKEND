import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError, ModelUnavailableError
from app.core.schemas import ErrorResponse
from app.domains.catalog.router import router as catalog_router
from app.domains.health.router import router as health_router
from app.domains.pricing.router import router as pricing_router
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
        yield

    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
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
    app.include_router(api)
    app.include_router(health_router)
    return app


app = create_app()
