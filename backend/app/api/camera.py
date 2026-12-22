"""Camera MJPEG stream and runtime source switching API endpoints."""

from __future__ import annotations

import asyncio
from typing import AsyncIterator, cast

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.core.security import require_api_token
from app.schemas.api import (
    CameraSourceRequest,
    CameraSourceResponse,
    CameraValidateResponse,
)
from app.services.camera.validator import CameraValidationError, validate_camera_source
from app.services.orchestrator import ParkingOrchestrator

router = APIRouter(prefix="/api/camera", tags=["camera"])


def _get_orchestrator(request: Request) -> ParkingOrchestrator:
    orchestrator = getattr(request.app.state, "orchestrator", None)
    if orchestrator is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="System orchestrator is not initialized",
        )
    return cast(ParkingOrchestrator, orchestrator)


_mjpeg_lock = asyncio.Lock()
_active_mjpeg_streams = 0


@router.get("/stream")
@limiter.limit("60/minute")
async def stream_camera_mjpeg(
    request: Request,
    overlay: bool = True,
) -> StreamingResponse:
    """Stream live SCADA-annotated MJPEG frames via multipart/x-mixed-replace."""
    global _active_mjpeg_streams
    orchestrator = _get_orchestrator(request)
    max_streams = get_settings().max_mjpeg_connections

    async with _mjpeg_lock:
        if _active_mjpeg_streams >= max_streams:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many concurrent MJPEG stream connections",
            )
        _active_mjpeg_streams += 1

    async def _guarded_stream() -> AsyncIterator[bytes]:
        global _active_mjpeg_streams
        try:
            async for chunk in orchestrator.generate_mjpeg_stream(overlay=overlay):
                yield chunk
        finally:
            async with _mjpeg_lock:
                _active_mjpeg_streams = max(0, _active_mjpeg_streams - 1)

    return StreamingResponse(
        _guarded_stream(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate",
            "Pragma": "no-cache",
        },
    )


@router.post("/validate", response_model=CameraValidateResponse)
@limiter.limit("60/minute")
async def validate_camera_source_endpoint(
    request: Request,
    payload: CameraSourceRequest,
    _token: str = Depends(require_api_token),
) -> CameraValidateResponse:
    """Validate a candidate camera source (SSRF & USB bounds) without switching."""
    _ = request
    try:
        source_type, target = validate_camera_source(
            payload.source_type, payload.source_url
        )
    except CameraValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    return CameraValidateResponse(
        valid=True,
        source_type=source_type,
        normalized_target=str(target if target is not None else ""),
        message="Kamera kaynağı doğrulandı.",
    )


@router.post("/source", response_model=CameraSourceResponse)
@limiter.limit("20/minute")
async def switch_camera_source(
    request: Request,
    payload: CameraSourceRequest,
    _token: str = Depends(require_api_token),
    db: Session = Depends(get_db),
) -> CameraSourceResponse:
    """Validate (SSRF-safe) and switch active camera source at runtime."""
    orchestrator = _get_orchestrator(request)
    return orchestrator.switch_camera_source(
        payload.source_type,
        payload.source_url,
        db,
    )
