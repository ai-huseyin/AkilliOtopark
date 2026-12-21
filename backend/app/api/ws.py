"""Real-time authenticated WebSocket telemetry endpoint."""

from __future__ import annotations

import logging
from typing import cast

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import verify_websocket_token
from app.services.orchestrator import ParkingOrchestrator, TelemetryConnectionManager

logger = logging.getLogger("aipark.api.ws")

router = APIRouter(tags=["websocket"])


@router.websocket("/ws/telemetry")
async def websocket_telemetry(
    websocket: WebSocket,
    token: str | None = Query(default=None),
) -> None:
    """Authenticated WebSocket streaming real-time parking & hardware telemetry."""
    settings = get_settings()
    if not verify_websocket_token(websocket, query_token=token, settings=settings):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Unauthorized")
        return

    ws_manager = cast(
        TelemetryConnectionManager | None,
        getattr(websocket.app.state, "ws_manager", None),
    )
    orchestrator = cast(
        ParkingOrchestrator | None,
        getattr(websocket.app.state, "orchestrator", None),
    )
    if ws_manager is None or orchestrator is None:
        await websocket.close(code=status.WS_1011_INTERNAL_ERROR, reason="Service unavailable")
        return

    await ws_manager.connect(websocket)
    try:
        with SessionLocal() as db:
            initial_state = orchestrator.get_dashboard_state(db)
        await websocket.send_json(
            {"type": "telemetry", "data": initial_state.model_dump(mode="json")}
        )

        while True:
            message = await websocket.receive_text()
            if message.strip().lower() == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.debug("WebSocket telemetry connection closed", exc_info=True)
    finally:
        await ws_manager.disconnect(websocket)
