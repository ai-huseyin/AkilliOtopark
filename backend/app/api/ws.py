"""Real-time authenticated WebSocket telemetry endpoint."""

from __future__ import annotations

import json
import logging
from typing import cast

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import verify_websocket_token
from app.services.orchestrator import ParkingOrchestrator, TelemetryConnectionManager

logger = logging.getLogger("aipark.api.ws")

router = APIRouter(tags=["websocket"])

MAX_WS_MESSAGE_BYTES = 1024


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

    accepted = await ws_manager.connect(websocket, max_connections=settings.max_ws_connections)
    if not accepted:
        await websocket.close(code=status.WS_1013_TRY_AGAIN_LATER, reason="Too many connections")
        return

    try:
        with SessionLocal() as db:
            initial_state = orchestrator.get_dashboard_state(db)
        await websocket.send_json(
            {"type": "telemetry", "data": initial_state.model_dump(mode="json")}
        )

        while True:
            message = await websocket.receive_text()
            if len(message.encode("utf-8")) > MAX_WS_MESSAGE_BYTES:
                await websocket.send_json(
                    {"type": "error", "detail": "Message size limit exceeded"}
                )
                await websocket.close(
                    code=status.WS_1009_MESSAGE_TOO_BIG,
                    reason="Message too big",
                )
                break

            stripped = message.strip()
            if stripped.lower() == "ping":
                await websocket.send_json({"type": "pong"})
                continue

            try:
                parsed = json.loads(stripped)
            except json.JSONDecodeError:
                await websocket.send_json(
                    {"type": "error", "detail": "Invalid JSON message"}
                )
                continue

            if isinstance(parsed, dict) and parsed.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
            else:
                await websocket.send_json(
                    {"type": "error", "detail": "Unsupported WebSocket message"}
                )
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.debug("WebSocket telemetry connection closed", exc_info=True)
    finally:
        await ws_manager.disconnect(websocket)
