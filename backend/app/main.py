"""AI-PARK FastAPI application entry point."""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import AsyncIterator

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.analytics import router as analytics_router
from app.api.camera import router as camera_router
from app.api.dashboard import router as dashboard_router
from app.api.hardware import router as hardware_router
from app.api.notifications import router as notifications_router
from app.api.roi import router as roi_router
from app.api.settings import router as settings_router
from app.api.ws import router as ws_router
from app.core.config import get_settings
from app.core.database import SessionLocal, init_db
from app.core.logging import setup_logging
from app.core.rate_limit import limiter
from app.core.security import SecurityHeadersMiddleware
from app.ml.predictor import OccupancyPredictor
from app.services.camera.stream_manager import StreamManager
from app.services.hardware.arduino_bridge import create_hardware_bridge
from app.services.orchestrator import ParkingOrchestrator, TelemetryConnectionManager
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

    hardware_bridge = create_hardware_bridge(
        port=settings.arduino_port,
        baudrate=settings.arduino_baudrate,
        demo_mode=settings.demo_mode,
        total_slots=settings.total_capacity,
    )
    ws_manager = TelemetryConnectionManager()
    orchestrator = ParkingOrchestrator(
        stream_manager=stream_manager,
        detector=detector,
        hardware_bridge=hardware_bridge,
        ws_manager=ws_manager,
        session_factory=SessionLocal,
        settings=settings,
    )
    orchestrator.start(loop=asyncio.get_running_loop())

    app.state.roi_manager = roi_manager
    app.state.detector = detector
    app.state.stream_manager = stream_manager
    app.state.hardware_bridge = hardware_bridge
    app.state.ws_manager = ws_manager
    app.state.orchestrator = orchestrator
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
        orchestrator.stop()
        stream_manager.stop()
        logger.info("AI-PARK backend shutting down")


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    debug=settings.debug and settings.app_env != "production",
    docs_url="/api/docs" if settings.app_env != "production" else None,
    redoc_url="/api/redoc" if settings.app_env != "production" else None,
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.include_router(dashboard_router)
app.include_router(camera_router)
app.include_router(hardware_router)
app.include_router(roi_router)
app.include_router(analytics_router)
app.include_router(notifications_router)
app.include_router(settings_router)
app.include_router(ws_router)

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With", "X-API-Key"],
)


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
