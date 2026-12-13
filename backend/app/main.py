"""FastAPI application entry point for SwarnaSetu."""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes_agents import router as agents_router
from app.api.routes_auth import router as auth_router
from app.api.routes_jobs import router as jobs_router
from app.api.routes_karigars import router as karigars_router
from app.api.routes_wastage import router as wastage_router
from app.core.auth import ensure_auth_configured
from app.core.config import settings
from app.db.database import SessionLocal, init_db
from app.db.seed import seed_if_empty
from app.models.schemas import ErrorResponse, HealthResponse
from app.services.errors import ServiceError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("swarnasetu")


def _mask_db_url(url: str) -> str:
    """Mask credentials if a Postgres/network URL is configured."""
    if "@" not in url or "://" not in url:
        return url
    scheme, rest = url.split("://", 1)
    _, host_part = rest.split("@", 1)
    return f"{scheme}://***@{host_part}"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """Initialize schema and auto-seed demo records if database is empty."""
    logger.info(
        "Starting SwarnaSetu API v%s (env=%s, db=%s, tolerance=%sg)",
        settings.APP_VERSION,
        settings.ENV,
        _mask_db_url(settings.DATABASE_URL),
        settings.SETTLEMENT_TOLERANCE_G,
    )
    ensure_auth_configured()
    init_db()
    if settings.AUTO_SEED:
        seeded = seed_if_empty()
        logger.info("Database auto-seed executed: seeded=%s", seeded)
    yield
    logger.info("Shutting down SwarnaSetu API.")


app = FastAPI(
    title="SwarnaSetu API",
    description="Voice-first gold custody and job-work trust ledger with zero-drift Decimal math.",
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type", "*"],
)


@app.exception_handler(ServiceError)
async def service_exception_handler(_request: Request, exc: ServiceError) -> JSONResponse:
    """Return consistent JSON error structure for typed domain service exceptions."""
    payload = ErrorResponse(error=exc.error_code, detail=jsonable_encoder(exc.detail))
    return JSONResponse(status_code=exc.status_code, content=payload.model_dump(mode="json"))


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return consistent JSON error structure for request validation failures."""
    payload = ErrorResponse(error="validation_error", detail=jsonable_encoder(exc.errors()))
    return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, content=payload.model_dump(mode="json"))


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Return consistent JSON error structure for HTTP exceptions."""
    err_code = "unauthorized" if exc.status_code == status.HTTP_401_UNAUTHORIZED else "http_error"
    payload = ErrorResponse(error=err_code, detail=exc.detail)
    return JSONResponse(status_code=exc.status_code, content=payload.model_dump(mode="json"))


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Catch unhandled server exceptions and return consistent JSON errors."""
    logger.exception("Unhandled server exception: %s", exc)
    detail = str(exc) if settings.ENV != "production" else "An unexpected internal error occurred."
    payload = ErrorResponse(error="internal_server_error", detail=detail)
    return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, content=payload.model_dump(mode="json"))


@app.get("/api/health", response_model=HealthResponse, tags=["system"])
def health_check() -> HealthResponse:
    """Verify service health and live database connectivity."""
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
    except Exception as exc:
        logger.error("Health check database probe failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="database_unavailable",
        ) from exc

    return HealthResponse(
        status="ok",
        db="connected",
        version=settings.APP_VERSION,
    )


app.include_router(auth_router)
app.include_router(jobs_router)
app.include_router(agents_router)
app.include_router(karigars_router)
app.include_router(wastage_router)

settings.media_dir.mkdir(parents=True, exist_ok=True)
(settings.media_dir / "evidence").mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=settings.media_dir), name="media")
