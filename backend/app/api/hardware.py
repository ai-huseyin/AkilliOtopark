"""Arduino serial port discovery and runtime hardware configuration endpoints."""

from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.core.security import require_api_token
from app.schemas.api import (
    HardwareConfigureRequest,
    HardwareConfigureResponse,
    HardwarePortsOut,
    SerialPortOut,
)
from app.services.hardware.arduino_bridge import list_serial_ports
from app.services.orchestrator import ParkingOrchestrator

router = APIRouter(prefix="/api/hardware", tags=["hardware"])

ALLOWED_BAUDRATES: frozenset[int] = frozenset(
    {1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200}
)


def _get_orchestrator(request: Request) -> ParkingOrchestrator:
    orchestrator = getattr(request.app.state, "orchestrator", None)
    if orchestrator is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="System orchestrator is not initialized",
        )
    return cast(ParkingOrchestrator, orchestrator)


@router.get("/ports", response_model=HardwarePortsOut)
@limiter.limit("60/minute")
async def get_hardware_ports(request: Request) -> HardwarePortsOut:
    """List available serial ports and current hardware bridge configuration."""
    orchestrator = _get_orchestrator(request)
    cfg = orchestrator.get_hardware_config()
    raw_ports = list_serial_ports()
    return HardwarePortsOut(
        ports=[SerialPortOut(**port) for port in raw_ports],
        current_port=cfg["current_port"],
        current_baudrate=cfg["current_baudrate"],
        mode=cfg["mode"],
        connected=cfg["connected"],
        ultrasonic_threshold_cm=cfg["ultrasonic_threshold_cm"],
        buzzer_enabled=cfg["buzzer_enabled"],
    )


@router.post("/configure", response_model=HardwareConfigureResponse)
@limiter.limit("20/minute")
async def configure_hardware(
    request: Request,
    payload: HardwareConfigureRequest,
    _token: str = Depends(require_api_token),
    db: Session = Depends(get_db),
) -> HardwareConfigureResponse:
    """Validate and apply Arduino serial/simulator configuration at runtime."""
    if payload.baudrate not in ALLOWED_BAUDRATES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Geçersiz baudrate: {payload.baudrate}. "
                f"Desteklenen değerler: {sorted(ALLOWED_BAUDRATES)}"
            ),
        )
    orchestrator = _get_orchestrator(request)
    return orchestrator.configure_hardware(
        mode=payload.mode,
        port=payload.port,
        baudrate=payload.baudrate,
        ultrasonic_threshold_cm=payload.ultrasonic_threshold_cm,
        buzzer_enabled=payload.buzzer_enabled,
        db=db,
    )
