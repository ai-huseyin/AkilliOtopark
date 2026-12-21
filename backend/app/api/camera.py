"""Camera MJPEG stream and runtime source switching API endpoints."""

from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.core.security import require_api_token
from app.schemas.api import CameraSourceRequest, CameraSourceResponse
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


@router.get("/stream")
@limiter.limit("60/minute")
async def stream_camera_mjpeg(
    request: Request,
    overlay: bool = True,
) -> StreamingResponse:
    """Stream live SCADA-annotated MJPEG frames via multipart/x-mixed-replace."""
    orchestrator = _get_orchestrator(request)
    return StreamingResponse(
        orchestrator.generate_mjpeg_stream(overlay=overlay),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate",
            "Pragma": "no-cache",
        },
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
