"""ROI calibration and camera snapshot API endpoints."""

from __future__ import annotations

import asyncio
import logging
from typing import cast

import cv2
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.core.security import require_api_token
from app.schemas.parking import SpotCode
from app.schemas.roi import FrameResolutionOut, ROIStateResponse, ROIUpdateRequest
from app.services.camera.stream_manager import StreamManager
from app.services.vision.detector import ParkingDetector
from app.services.vision.roi_manager import ROIManager

logger = logging.getLogger("aipark.api.roi")

router = APIRouter(prefix="/api", tags=["roi"])


def _get_roi_manager(request: Request) -> ROIManager:
    manager = getattr(request.app.state, "roi_manager", None)
    if manager is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ROI manager is not initialized",
        )
    return cast(ROIManager, manager)


def _get_stream_manager(request: Request) -> StreamManager:
    manager = getattr(request.app.state, "stream_manager", None)
    if manager is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Camera stream manager is not initialized",
        )
    return cast(StreamManager, manager)


def _build_roi_response(
    roi_manager: ROIManager,
    stream_manager: StreamManager,
) -> ROIStateResponse:
    raw_rois = roi_manager.get_all_rois()
    typed_rois = {cast(SpotCode, code): pts for code, pts in raw_rois.items()}
    return ROIStateResponse(
        rois=typed_rois,
        resolution=FrameResolutionOut(
            width=stream_manager.target_width,
            height=stream_manager.target_height,
        ),
        version=roi_manager.version,
    )


@router.get("/roi", response_model=ROIStateResponse)
@limiter.limit("60/minute")
async def get_rois(request: Request) -> ROIStateResponse:
    """Return current normalized P1..P4 ROI polygons and active frame resolution."""
    roi_manager = _get_roi_manager(request)
    stream_manager = _get_stream_manager(request)
    return _build_roi_response(roi_manager, stream_manager)


@router.put("/roi", response_model=ROIStateResponse)
@limiter.limit("30/minute")
async def update_rois(
    request: Request,
    payload: ROIUpdateRequest,
    _token: str = Depends(require_api_token),
    db: Session = Depends(get_db),
) -> ROIStateResponse:
    """Validate, persist to DB, and immediately apply new ROI polygons to detector."""
    roi_manager = _get_roi_manager(request)
    stream_manager = _get_stream_manager(request)

    try:
        roi_manager.update_from_dict(dict(payload.rois))
        roi_manager.save_to_db(db)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    detector: ParkingDetector | None = getattr(request.app.state, "detector", None)
    if detector is not None and detector.roi_manager is not roi_manager:
        detector.roi_manager.update_from_dict(roi_manager.get_all_rois())

    logger.info(
        "Updated parking ROI configuration",
        extra={"roi_version": roi_manager.version},
    )
    return _build_roi_response(roi_manager, stream_manager)


@router.post("/roi/reset", response_model=ROIStateResponse)
@limiter.limit("20/minute")
async def reset_rois(
    request: Request,
    _token: str = Depends(require_api_token),
    db: Session = Depends(get_db),
) -> ROIStateResponse:
    """Reset all P1..P4 ROI polygons to the default 4-bay grid and persist to DB."""
    roi_manager = _get_roi_manager(request)
    stream_manager = _get_stream_manager(request)

    roi_manager.reset_defaults()
    roi_manager.save_to_db(db)

    detector: ParkingDetector | None = getattr(request.app.state, "detector", None)
    if detector is not None and detector.roi_manager is not roi_manager:
        detector.roi_manager.update_from_dict(roi_manager.get_all_rois())

    logger.info(
        "Reset parking ROI configuration to defaults",
        extra={"roi_version": roi_manager.version},
    )
    return _build_roi_response(roi_manager, stream_manager)


@router.get("/camera/snapshot")
@limiter.limit("60/minute")
async def get_camera_snapshot(request: Request) -> Response:
    """Return a single high-quality JPEG frame for ROI calibration background."""
    stream_manager = _get_stream_manager(request)

    frame = stream_manager.get_latest_frame()
    if frame is None:
        # Wait briefly if the capture thread just started
        for _ in range(25):
            await asyncio.sleep(0.02)
            frame = stream_manager.get_latest_frame()
            if frame is not None:
                break

    if frame is not None:
        ok, encoded = cv2.imencode(
            ".jpg",
            frame,
            [int(cv2.IMWRITE_JPEG_QUALITY), 92],
        )
        if ok:
            return Response(
                content=encoded.tobytes(),
                media_type="image/jpeg",
                headers={
                    "Cache-Control": "no-store, no-cache, must-revalidate",
                },
            )

    jpeg_bytes = stream_manager.get_latest_jpeg()
    if jpeg_bytes is not None:
        return Response(
            content=jpeg_bytes,
            media_type="image/jpeg",
            headers={
                "Cache-Control": "no-store, no-cache, must-revalidate",
            },
        )

    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Camera frame is not available",
    )
