"""AI-PARK FastAPI application entry point."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import AsyncIterator

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.analytics import router as analytics_router
from app.api.roi import router as roi_router
from app.core.config import get_settings
from app.core.database import SessionLocal, init_db
from app.core.logging import setup_logging
from app.core.rate_limit import limiter
from app.ml.predictor import OccupancyPredictor
from app.services.camera.stream_manager import StreamManager
from app.services.seed import seed_initial_data
from app.services.vision.detector import ParkingDetector
from app.services.vision.roi_manager import ROIManager

settings = get_settings()
logger = setup_logging(settings.log_level)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown lifecycle."""
    init_db()
    with SessionLocal() as db:
        seed_result = seed_initial_data(db)
        roi_manager = ROIManager()
        roi_manager.load_from_db(db)

    detector = ParkingDetector(roi_manager=roi_manager)
    stream_manager = StreamManager(
        source_type=settings.camera_source_type,
        source_url=settings.camera_source_url,
        target_fps=settings.camera_stream_fps,
    )
    try:
        stream_manager.start()
    except Exception as exc:
        logger.warning(
            "Configured camera source failed at startup; falling back to demo",
            extra={"source_type": settings.camera_source_type, "error": str(exc)},
        )
        stream_manager = StreamManager(
            source_type="demo",
            target_fps=settings.camera_stream_fps,
        )
        stream_manager.start()

    app.state.roi_manager = roi_manager
    app.state.detector = detector
    app.state.stream_manager = stream_manager
    app.state.predictor = OccupancyPredictor(capacity=settings.total_capacity)

    logger.info(
        "AI-PARK backend starting",
        extra={
            "app_env": settings.app_env,
            "demo_mode": settings.demo_mode,
            "total_capacity": settings.total_capacity,
            "seed_result": seed_result,
            "roi_version": roi_manager.version,
        },
    )
    try:
        yield
    finally:
        stream_manager.stop()
        logger.info("AI-PARK backend shutting down")


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    docs_url="/api/docs" if settings.app_env != "production" else None,
    redoc_url="/api/redoc" if settings.app_env != "production" else None,
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.include_router(roi_router)
app.include_router(analytics_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Attach mandatory HTTP security headers to every response."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data: blob:; "
        "style-src 'self' 'unsafe-inline'; script-src 'self'"
    )
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Return structured JSON error without leaking internal paths or stack traces."""
    logger.error("Unhandled application error", exc_info=exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error"},
    )


@app.get("/api/health", tags=["system"])
@limiter.limit("60/minute")
async def health_check(request: Request) -> dict[str, object]:
    """Return service health status and safe runtime metadata."""
    _ = request
    return {
        "status": "ok",
        "app": settings.app_name,
        "env": settings.app_env,
        "demo_mode": settings.demo_mode,
        "total_capacity": settings.total_capacity,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
