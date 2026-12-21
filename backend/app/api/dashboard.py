"""Dashboard state, barrier control, and demo mode API endpoints."""

from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.core.security import require_api_token
from app.schemas.api import (
    BarrierControlRequest,
    BarrierControlResponse,
    DashboardStateOut,
    DemoModeRequest,
    DemoModeResponse,
    SpotOverrideRequest,
    SpotOverrideResponse,
)
from app.schemas.parking import SpotCode
from app.services.orchestrator import ParkingOrchestrator

router = APIRouter(prefix="/api", tags=["dashboard"])


def _get_orchestrator(request: Request) -> ParkingOrchestrator:
    orchestrator = getattr(request.app.state, "orchestrator", None)
    if orchestrator is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="System orchestrator is not initialized",
        )
    return cast(ParkingOrchestrator, orchestrator)


@router.get("/dashboard/state", response_model=DashboardStateOut)
@limiter.limit("120/minute")
async def get_dashboard_state(
    request: Request,
    db: Session = Depends(get_db),
) -> DashboardStateOut:
    """Return real-time parking spots, hardware telemetry, FPS, and system status."""
    orchestrator = _get_orchestrator(request)
    return orchestrator.get_dashboard_state(db)


@router.post("/barrier/control", response_model=BarrierControlResponse)
@limiter.limit("20/minute")
async def control_barrier(
    request: Request,
    payload: BarrierControlRequest,
    _token: str = Depends(require_api_token),
    db: Session = Depends(get_db),
) -> BarrierControlResponse:
    """Send open/close/auto command to entry barrier with safety interlock."""
    orchestrator = _get_orchestrator(request)
    return orchestrator.control_barrier(payload.action, db)


@router.post("/system/demo-mode", response_model=DemoModeResponse)
@limiter.limit("20/minute")
async def toggle_demo_mode(
    request: Request,
    payload: DemoModeRequest,
    _token: str = Depends(require_api_token),
    db: Session = Depends(get_db),
) -> DemoModeResponse:
    """Enable or disable one-click Demo Mode."""
    orchestrator = _get_orchestrator(request)
    return orchestrator.set_demo_mode(payload.enabled, db)


@router.post("/spots/{spot_code}/override", response_model=SpotOverrideResponse)
@limiter.limit("30/minute")
async def override_parking_spot(
    request: Request,
    spot_code: SpotCode,
    payload: SpotOverrideRequest,
    _token: str = Depends(require_api_token),
    db: Session = Depends(get_db),
) -> SpotOverrideResponse:
    """Manually override a parking spot occupancy state."""
    orchestrator = _get_orchestrator(request)
    return orchestrator.override_spot_state(spot_code, payload.is_occupied, db)
