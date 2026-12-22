"""Central orchestrator coordinating Vision, Arduino Hardware, DB, and WebSocket."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import logging
import threading
import time
from typing import Any, AsyncIterator, Callable, Literal

import cv2
from fastapi import HTTPException, WebSocket, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.schemas.api import (
    BarrierControlResponse,
    CameraSourceResponse,
    DashboardStateOut,
    DemoModeResponse,
    HardwareConfigureResponse,
    SpotOverrideResponse,
)
from app.schemas.parking import (
    OccupancyLogCreate,
    ParkingSpotOut,
    ParkingSpotUpdate,
    SpotCode,
)
from app.models.system import Notification
from app.schemas.system import (
    NotificationCreate,
    NotificationOut,
    SystemSettingCreate,
    TelemetrySnapshotCreate,
)
from app.services import repository
from app.services.camera.stream_manager import StreamManager
from app.services.hardware.arduino_bridge import (
    BaseHardwareBridge,
    SimulatedArduinoBridge,
    create_hardware_bridge,
    list_serial_ports,
)
from app.services.notifications import NotificationRulesEngine
from app.services.vision.detector import (
    ParkingDetector,
    draw_scada_overlay,
    persist_occupancy_events,
)

logger = logging.getLogger("aipark.orchestrator")


class TelemetryConnectionManager:
    """Manages active WebSocket telemetry subscribers."""

    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(
        self,
        websocket: WebSocket,
        *,
        max_connections: int = 20,
    ) -> bool:
        """Accept and register an authenticated WebSocket client within connection limit."""
        async with self._lock:
            if len(self._connections) >= max_connections:
                return False
            await websocket.accept()
            self._connections.add(websocket)
            return True

    async def disconnect(self, websocket: WebSocket) -> None:
        """Unregister a disconnected WebSocket client."""
        async with self._lock:
            self._connections.discard(websocket)

    @property
    def active_count(self) -> int:
        """Return number of connected WebSocket clients."""
        return len(self._connections)

    async def broadcast_json(self, payload: dict[str, Any]) -> None:
        """Broadcast a JSON telemetry packet to all connected clients."""
        async with self._lock:
            targets = list(self._connections)

        if not targets:
            return

        stale: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(payload)
            except Exception:
                stale.append(ws)

        if stale:
            async with self._lock:
                for ws in stale:
                    self._connections.discard(ws)


class ParkingOrchestrator:
    """Coordinates background CV analysis, hardware bridge, DB persistence, and WS push."""

    def __init__(
        self,
        *,
        stream_manager: StreamManager,
        detector: ParkingDetector,
        hardware_bridge: BaseHardwareBridge,
        ws_manager: TelemetryConnectionManager,
        session_factory: Callable[[], Session],
        settings: Settings | None = None,
        rules_engine: NotificationRulesEngine | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self.stream_manager = stream_manager
        self.detector = detector
        self.hardware_bridge = hardware_bridge
        self.ws_manager = ws_manager
        self._session_factory = session_factory
        self.rules_engine = rules_engine or NotificationRulesEngine()

        self._demo_mode = bool(self._settings.demo_mode)
        self._total_capacity = int(self._settings.total_capacity)
        self._analysis_fps = int(self._settings.camera_analysis_fps)
        self._arduino_port = str(self._settings.arduino_port)
        self._arduino_baudrate = int(self._settings.arduino_baudrate)
        self._ultrasonic_threshold_cm = 15.0
        self._buzzer_enabled = True

        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._state_lock = threading.Lock()
        self._frame_lock = threading.Lock()
        self._latest_annotated_jpeg: bytes | None = None
        self._last_ws_push_mono = 0.0
        self._last_snapshot_mono = 0.0
        self._last_rules_mono = 0.0
        self._demo_gate_close_at = 0.0

    @property
    def demo_mode(self) -> bool:
        """Return whether Demo Mode is currently active."""
        with self._state_lock:
            return self._demo_mode

    def start(self, loop: asyncio.AbstractEventLoop | None = None) -> None:
        """Initialize hardware bridge, sync detector state from DB, and start worker."""
        self._loop = loop
        self.hardware_bridge.connect()

        with self._session_factory() as db:
            self._load_persisted_runtime_settings(db)
            spots = repository.list_parking_spots(db)
            for spot in spots:
                self.detector.debouncer.set_initial_state(
                    spot.code, bool(spot.is_occupied)
                )
            free_count = sum(1 for s in spots if not s.is_occupied)
            self.rules_engine.set_initial_capacity_state(free_count)
            self.hardware_bridge.send_status(
                free=free_count, total=self._total_capacity
            )

        if self._thread is not None and self._thread.is_alive():
            return

        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._worker_loop,
            name="parking-orchestrator-worker",
            daemon=True,
        )
        self._thread.start()
        logger.info(
            "ParkingOrchestrator started",
            extra={"demo_mode": self._demo_mode, "analysis_fps": self._analysis_fps},
        )

    def stop(self, timeout_sec: float = 3.0) -> None:
        """Stop background orchestrator thread and disconnect hardware."""
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout_sec)
        self._thread = None
        self.hardware_bridge.disconnect()
        logger.info("ParkingOrchestrator stopped")

    def _worker_loop(self) -> None:
        """Background daemon loop running OpenCV analysis without blocking asyncio."""
        interval = 1.0 / float(max(1, self._analysis_fps))
        self._last_ws_push_mono = time.monotonic()
        self._last_snapshot_mono = time.monotonic()
        self._last_rules_mono = time.monotonic()

        while not self._stop_event.is_set():
            tick_start = time.monotonic()
            state_changed = False

            try:
                frame = self.stream_manager.get_latest_frame()
                if frame is not None:
                    analysis = self.detector.analyze_frame(frame)
                    annotated = draw_scada_overlay(
                        frame, analysis, self.detector.roi_manager
                    )
                    ok, encoded = cv2.imencode(
                        ".jpg",
                        annotated,
                        [int(cv2.IMWRITE_JPEG_QUALITY), self.stream_manager.jpeg_quality],
                    )
                    if ok:
                        with self._frame_lock:
                            self._latest_annotated_jpeg = encoded.tobytes()

                    if analysis.events:
                        state_changed = True
                        with self._session_factory() as db:
                            source: Literal["DEMO", "CAMERA"] = (
                                "DEMO" if self.demo_mode else "CAMERA"
                            )
                            persist_occupancy_events(db, analysis, source=source)
                            self.hardware_bridge.send_status(
                                free=analysis.free_count, total=self._total_capacity
                            )
                            if (
                                self.demo_mode
                                and isinstance(self.hardware_bridge, SimulatedArduinoBridge)
                                and any(ev.event_type == "ENTER" for ev in analysis.events)
                            ):
                                self.hardware_bridge.set_simulated_distance(9.5)
                                self.hardware_bridge.open_barrier()
                                self._demo_gate_close_at = time.monotonic() + 2.0
                            created = self._handle_capacity_notifications(
                                db, analysis.free_count
                            )
                            self._schedule_notification_broadcast(created)

                now_mono = time.monotonic()
                if (
                    self._demo_gate_close_at > 0.0
                    and now_mono >= self._demo_gate_close_at
                    and isinstance(self.hardware_bridge, SimulatedArduinoBridge)
                ):
                    self._demo_gate_close_at = 0.0
                    self.hardware_bridge.close_barrier()
                    self.hardware_bridge.set_simulated_distance(85.0)
                    state_changed = True
                if now_mono - self._last_rules_mono >= 2.0:
                    self._last_rules_mono = now_mono
                    self._evaluate_periodic_rules()

                if now_mono - self._last_snapshot_mono >= 10.0:
                    self._last_snapshot_mono = now_mono
                    self._persist_telemetry_snapshot()

                if state_changed or (now_mono - self._last_ws_push_mono >= 1.0):
                    self._last_ws_push_mono = now_mono
                    self._schedule_ws_broadcast()
            except Exception:
                logger.exception("Error in ParkingOrchestrator worker loop")

            elapsed = time.monotonic() - tick_start
            sleep_for = interval - elapsed
            if sleep_for > 0:
                self._stop_event.wait(timeout=sleep_for)

    def _handle_capacity_notifications(
        self, db: Session, free_count: int
    ) -> list[Notification]:
        """Delegate capacity transition notifications to the cooldown-aware rules engine."""
        return self.rules_engine.evaluate_capacity(
            db, free_count=free_count, total_capacity=self._total_capacity
        )

    def _evaluate_periodic_rules(self) -> None:
        """Evaluate camera health and barrier-blocked rules periodically."""
        try:
            hw = self.hardware_bridge.get_telemetry()
            stream = self.stream_manager.get_status()
            provider_info = stream.get("provider", {})
            camera_connected = bool(provider_info.get("connected", False))
            free_count = max(0, min(self._total_capacity, int(hw.free_slots)))

            with self._session_factory() as db:
                created = self.rules_engine.evaluate_tick(
                    db,
                    free_count=free_count,
                    total_capacity=self._total_capacity,
                    camera_connected=camera_connected,
                    ultrasonic_cm=hw.dist_cm,
                    gate_trigger=hw.gate_trigger,
                )
            if created:
                self._schedule_notification_broadcast(created)
                self._schedule_ws_broadcast()
        except Exception:
            logger.exception("Failed to evaluate periodic notification rules")

    def _schedule_notification_broadcast(
        self, notifications: list[Notification]
    ) -> None:
        """Broadcast newly generated notifications to WebSocket subscribers."""
        if not notifications or self._loop is None or self.ws_manager.active_count == 0:
            return
        if self._loop.is_closed():
            return

        payloads = [
            NotificationOut.model_validate(item).model_dump(mode="json")
            for item in notifications
        ]

        async def _push_notifications() -> None:
            for item_payload in payloads:
                await self.ws_manager.broadcast_json(
                    {"type": "notification", "data": item_payload}
                )

        try:
            asyncio.run_coroutine_threadsafe(_push_notifications(), self._loop)
        except RuntimeError:
            pass

    def _persist_telemetry_snapshot(self) -> None:
        """Store a periodic TelemetrySnapshot row for ML and analytics."""
        try:
            hw = self.hardware_bridge.get_telemetry()
            stream = self.stream_manager.get_status()
            free_count = max(0, min(self._total_capacity, int(hw.free_slots)))
            occupied_count = self._total_capacity - free_count
            with self._session_factory() as db:
                repository.create_telemetry_snapshot(
                    db,
                    TelemetrySnapshotCreate(
                        occupied_count=occupied_count,
                        free_count=free_count,
                        barrier_state=hw.barrier,
                        ultrasonic_cm=hw.dist_cm,
                        fps=float(stream.get("actual_fps", 0.0)),
                    ),
                )
        except Exception:
            logger.exception("Failed to persist periodic telemetry snapshot")

    def _schedule_ws_broadcast(self) -> None:
        """Schedule an async WebSocket broadcast from the worker thread."""
        if self._loop is None or self.ws_manager.active_count == 0:
            return
        if self._loop.is_closed():
            return

        async def _push() -> None:
            with self._session_factory() as db:
                state = self.get_dashboard_state(db)
            await self.ws_manager.broadcast_json(
                {"type": "telemetry", "data": state.model_dump(mode="json")}
            )

        try:
            asyncio.run_coroutine_threadsafe(_push(), self._loop)
        except RuntimeError:
            pass

    def get_latest_stream_jpeg(self, *, overlay: bool = True) -> bytes | None:
        """Return latest SCADA-annotated JPEG or raw stream JPEG when overlay is disabled."""
        if overlay:
            with self._frame_lock:
                if self._latest_annotated_jpeg is not None:
                    return self._latest_annotated_jpeg
        return self.stream_manager.get_latest_jpeg()

    async def generate_mjpeg_stream(self, *, overlay: bool = True) -> AsyncIterator[bytes]:
        """Async generator yielding multipart/x-mixed-replace MJPEG stream frames."""
        interval = 1.0 / float(max(1, self.stream_manager.target_fps))
        while not self._stop_event.is_set():
            jpeg = self.get_latest_stream_jpeg(overlay=overlay)
            if jpeg is not None:
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
                )
            await asyncio.sleep(interval)

    def get_dashboard_state(self, db: Session) -> DashboardStateOut:
        """Assemble current dashboard state from DB, hardware bridge, and camera."""
        db_spots = repository.list_parking_spots(db)
        spots_out = [ParkingSpotOut.model_validate(s) for s in db_spots]
        occupied_count = sum(1 for s in spots_out if s.is_occupied)
        free_count = max(0, self._total_capacity - occupied_count)
        occupancy_rate = round((occupied_count / float(self._total_capacity)) * 100.0, 1)

        hw = self.hardware_bridge.get_telemetry()
        stream = self.stream_manager.get_status()
        provider_info = stream.get("provider", {})

        return DashboardStateOut(
            spots=spots_out,
            occupied_count=occupied_count,
            free_count=free_count,
            total_capacity=self._total_capacity,
            occupancy_rate=occupancy_rate,
            barrier_state=hw.barrier,
            ultrasonic_cm=hw.dist_cm,
            gate_trigger=hw.gate_trigger,
            hardware_mode=hw.mode,
            hardware_connected=hw.connected,
            lcd_line1=hw.lcd_line1,
            lcd_line2=hw.lcd_line2,
            led_green=free_count > 0,
            led_red=free_count == 0,
            fps=float(stream.get("actual_fps", 0.0)),
            camera_source_type=str(provider_info.get("source_type", "demo")),
            camera_connected=bool(provider_info.get("connected", False)),
            demo_mode=self.demo_mode,
            unread_notifications=repository.count_unread_notifications(db),
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    def control_barrier(
        self,
        action: Literal["open", "close", "auto"],
        db: Session,
    ) -> BarrierControlResponse:
        """Execute barrier command while enforcing full-capacity safety interlock."""
        spots = repository.list_parking_spots(db)
        free_count = max(0, self._total_capacity - sum(1 for s in spots if s.is_occupied))
        self.hardware_bridge.send_status(free=free_count, total=self._total_capacity)

        if action == "open":
            if free_count <= 0:
                self.hardware_bridge.open_barrier()
                notif = repository.create_notification(
                    db,
                    NotificationCreate(
                        level="WARNING",
                        category="barrier",
                        title="Bariyer Açma Reddedildi",
                        message="Otopark dolu (0 boş yer) olduğu için güvenlik kilidi bariyer açmayı engelledi.",
                    ),
                )
                self._schedule_notification_broadcast([notif])
                self._schedule_ws_broadcast()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Parking lot is full; safety interlock prevents opening the barrier",
                )
            accepted = self.hardware_bridge.open_barrier()
            hw = self.hardware_bridge.get_telemetry()
            self._schedule_ws_broadcast()
            return BarrierControlResponse(
                accepted=accepted,
                action="open",
                barrier_state=hw.barrier,
                free_count=free_count,
                message="Bariyer açıldı",
            )

        if action == "close":
            accepted = self.hardware_bridge.close_barrier()
            hw = self.hardware_bridge.get_telemetry()
            self._schedule_ws_broadcast()
            return BarrierControlResponse(
                accepted=accepted,
                action="close",
                barrier_state=hw.barrier,
                free_count=free_count,
                message="Bariyer kapatıldı",
            )

        # auto
        hw = self.hardware_bridge.get_telemetry()
        if free_count > 0 and hw.gate_trigger:
            accepted = self.hardware_bridge.open_barrier()
            msg = "Otomatik mod: araç algılandı, bariyer açıldı"
        else:
            accepted = self.hardware_bridge.close_barrier()
            msg = "Otomatik mod: bariyer kapalı konumda"
        hw_after = self.hardware_bridge.get_telemetry()
        self._schedule_ws_broadcast()
        return BarrierControlResponse(
            accepted=accepted,
            action="auto",
            barrier_state=hw_after.barrier,
            free_count=free_count,
            message=msg,
        )

    def override_spot_state(
        self,
        spot_code: SpotCode,
        is_occupied: bool,
        db: Session,
    ) -> SpotOverrideResponse:
        """Manually override a parking spot's occupancy state and sync hardware/WS."""
        updated = repository.update_parking_spot(
            db,
            spot_code,
            ParkingSpotUpdate(is_occupied=is_occupied, confidence=1.0),
        )
        if updated is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Parking spot {spot_code} not found",
            )

        self.detector.debouncer.set_initial_state(spot_code, is_occupied)
        all_spots = repository.list_parking_spots(db)
        occupied_count = sum(1 for s in all_spots if s.is_occupied)
        free_count = max(0, self._total_capacity - occupied_count)

        self.hardware_bridge.send_status(free=free_count, total=self._total_capacity)
        repository.create_occupancy_log(
            db,
            OccupancyLogCreate(
                spot_code=spot_code,
                event_type="MANUAL_OVERRIDE",
                occupied_count=occupied_count,
                duration_seconds=None,
                source="DEMO" if self.demo_mode else "CAMERA",
            ),
        )
        created = self._handle_capacity_notifications(db, free_count)
        self._schedule_notification_broadcast(created)
        self._schedule_ws_broadcast()

        status_label = "DOLU" if is_occupied else "BOŞ"
        return SpotOverrideResponse(
            spot=ParkingSpotOut.model_validate(updated),
            free_count=free_count,
            occupied_count=occupied_count,
            message=f"{spot_code} manuel olarak {status_label} işaretlendi",
        )

    def set_demo_mode(self, enabled: bool, db: Session) -> DemoModeResponse:
        """Toggle Demo Mode and reconfigure camera/hardware bridges safely."""
        with self._state_lock:
            self._demo_mode = bool(enabled)

        repository.upsert_setting(
            db,
            SystemSettingCreate(
                key="demo_mode",
                value="true" if enabled else "false",
                value_type="bool",
            ),
        )

        if enabled:
            try:
                self.stream_manager.switch_source("demo", "")
            except Exception:
                logger.exception("Failed switching stream to demo mode")

            old_bridge = self.hardware_bridge
            new_bridge = create_hardware_bridge(
                port="SIMULATED",
                baudrate=self._settings.arduino_baudrate,
                demo_mode=True,
                total_slots=self._total_capacity,
            )
            new_bridge.connect()
            self.hardware_bridge = new_bridge
            old_bridge.disconnect()
        else:
            old_bridge = self.hardware_bridge
            new_bridge = create_hardware_bridge(
                port=self._settings.arduino_port,
                baudrate=self._settings.arduino_baudrate,
                demo_mode=False,
                total_slots=self._total_capacity,
            )
            new_bridge.connect()
            self.hardware_bridge = new_bridge
            old_bridge.disconnect()

        spots = repository.list_parking_spots(db)
        free_count = max(0, self._total_capacity - sum(1 for s in spots if s.is_occupied))
        self.hardware_bridge.send_status(free=free_count, total=self._total_capacity)

        notif = repository.create_notification(
            db,
            NotificationCreate(
                level="INFO",
                category="system",
                title="Demo Modu Güncellendi",
                message=f"Demo Modu {'aktif edildi' if enabled else 'kapatıldı'}.",
            ),
        )
        self._schedule_notification_broadcast([notif])
        self._schedule_ws_broadcast()

        hw = self.hardware_bridge.get_telemetry()
        stream = self.stream_manager.get_status()
        return DemoModeResponse(
            demo_mode=self.demo_mode,
            camera_source_type=str(stream.get("provider", {}).get("source_type", "demo")),
            hardware_mode=hw.mode,
            message=f"Demo Modu {'aktif' if enabled else 'pasif'}",
        )

    def switch_camera_source(
        self,
        source_type: str,
        source_url: str,
        db: Session,
    ) -> CameraSourceResponse:
        """Validate (SSRF-safe) and switch camera stream source at runtime."""
        try:
            provider_status = self.stream_manager.switch_source(source_type, source_url)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc
        except RuntimeError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Failed to connect to camera source: {exc}",
            ) from exc

        with self._frame_lock:
            self._latest_annotated_jpeg = None

        repository.upsert_setting(
            db,
            SystemSettingCreate(
                key="camera_source_type",
                value=source_type,
                value_type="string",
            ),
        )
        repository.upsert_setting(
            db,
            SystemSettingCreate(
                key="camera_source_url",
                value=source_url,
                value_type="string",
            ),
        )
        self._schedule_ws_broadcast()

        stream_status = self.stream_manager.get_status()
        return CameraSourceResponse(
            source_type=str(provider_status.get("source_type", source_type)),
            connected=bool(provider_status.get("connected", False)),
            resolution=str(stream_status.get("resolution", "640x360")),
            target_fps=int(stream_status.get("target_fps", 15)),
        )

    def _load_persisted_runtime_settings(self, db: Session) -> None:
        """Apply persisted vision and hardware settings from DB on startup."""
        rows = {row.key: row.value for row in repository.list_settings(db)}
        self.apply_runtime_settings(rows, broadcast=False)

    def get_hardware_config(self) -> dict[str, Any]:
        """Return current hardware port, baudrate, threshold, and buzzer config."""
        hw = self.hardware_bridge.get_telemetry()
        with self._state_lock:
            return {
                "current_port": hw.port or self._arduino_port,
                "current_baudrate": self._arduino_baudrate,
                "mode": hw.mode,
                "connected": hw.connected,
                "ultrasonic_threshold_cm": self._ultrasonic_threshold_cm,
                "buzzer_enabled": self._buzzer_enabled,
            }

    def configure_hardware(
        self,
        *,
        mode: Literal["serial", "simulated"],
        port: str,
        baudrate: int,
        ultrasonic_threshold_cm: float,
        buzzer_enabled: bool,
        db: Session,
    ) -> HardwareConfigureResponse:
        """Validate, persist, and dynamically reconfigure hardware bridge."""
        clean_port = (port or "").strip()
        if mode == "serial":
            if not clean_port:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Seri mod için geçerli bir port adı gereklidir.",
                )
            available_ports = {item["device"] for item in list_serial_ports()}
            if clean_port not in available_ports:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=f"Seçilen seri port sistemde bulunamadı: {clean_port}",
                )
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Gerçek Arduino modu için geçerli bir seri port seçilmelidir.",
            )

        effective_port = "SIMULATED" if mode == "simulated" else clean_port
        old_bridge = self.hardware_bridge
        new_bridge = create_hardware_bridge(
            port=effective_port,
            baudrate=baudrate,
            demo_mode=(mode == "simulated"),
            total_slots=self._total_capacity,
        )
        new_bridge.connect()
        self.hardware_bridge = new_bridge
        old_bridge.disconnect()

        with self._state_lock:
            self._arduino_port = clean_port or self._arduino_port
            self._arduino_baudrate = int(baudrate)
            self._ultrasonic_threshold_cm = float(ultrasonic_threshold_cm)
            self._buzzer_enabled = bool(buzzer_enabled)
            if mode == "serial":
                self._demo_mode = False

        settings_to_persist = [
            SystemSettingCreate(key="hardware_mode", value=mode, value_type="string"),
            SystemSettingCreate(
                key="arduino_port",
                value=clean_port or "SIMULATED",
                value_type="string",
            ),
            SystemSettingCreate(
                key="arduino_baudrate", value=str(baudrate), value_type="int"
            ),
            SystemSettingCreate(
                key="ultrasonic_threshold_cm",
                value=f"{float(ultrasonic_threshold_cm):.1f}",
                value_type="float",
            ),
            SystemSettingCreate(
                key="buzzer_enabled",
                value="true" if buzzer_enabled else "false",
                value_type="bool",
            ),
        ]
        for item in settings_to_persist:
            repository.upsert_setting(db, item)

        spots = repository.list_parking_spots(db)
        free_count = max(0, self._total_capacity - sum(1 for s in spots if s.is_occupied))
        self.hardware_bridge.send_status(
            free=free_count,
            total=self._total_capacity,
            buzzer="BEEP" if buzzer_enabled else None,
        )
        self._schedule_ws_broadcast()

        hw = self.hardware_bridge.get_telemetry()
        return HardwareConfigureResponse(
            mode=hw.mode,
            connected=hw.connected,
            port=hw.port or (clean_port if mode == "serial" else "SIMULATED"),
            baudrate=self._arduino_baudrate,
            ultrasonic_threshold_cm=self._ultrasonic_threshold_cm,
            buzzer_enabled=self._buzzer_enabled,
            message=(
                f"Donanım {hw.mode} moduna geçirildi ({hw.port or 'SIMULATED'}, {baudrate} bps)."
            ),
        )

    def apply_runtime_settings(
        self,
        settings_map: dict[str, str],
        *,
        broadcast: bool = True,
    ) -> None:
        """Apply vision and system threshold settings to live components."""
        if "occupancy_threshold" in settings_map:
            try:
                threshold = float(settings_map["occupancy_threshold"])
                if 0.05 <= threshold <= 0.95:
                    self.detector.occupancy_threshold = threshold
                    self.detector.hysteresis_delta = min(
                        self.detector.hysteresis_delta, round(threshold * 0.25, 4)
                    )
            except ValueError:
                pass

        if "debounce_frames" in settings_map:
            try:
                frames = int(settings_map["debounce_frames"])
                if 1 <= frames <= 30:
                    self.detector.debouncer.required_frames = frames
            except ValueError:
                pass

        if "camera_analysis_fps" in settings_map:
            try:
                fps = int(settings_map["camera_analysis_fps"])
                if 1 <= fps <= 30:
                    with self._state_lock:
                        self._analysis_fps = fps
            except ValueError:
                pass

        if "ultrasonic_threshold_cm" in settings_map:
            try:
                dist = float(settings_map["ultrasonic_threshold_cm"])
                if 2.0 <= dist <= 400.0:
                    with self._state_lock:
                        self._ultrasonic_threshold_cm = dist
            except ValueError:
                pass

        if "buzzer_enabled" in settings_map:
            raw_buzzer = settings_map["buzzer_enabled"].strip().lower()
            if raw_buzzer in {"true", "false"}:
                with self._state_lock:
                    self._buzzer_enabled = raw_buzzer == "true"

        if "arduino_port" in settings_map and settings_map["arduino_port"].strip():
            with self._state_lock:
                self._arduino_port = settings_map["arduino_port"].strip()

        if "arduino_baudrate" in settings_map:
            try:
                baud = int(settings_map["arduino_baudrate"])
                if 1200 <= baud <= 115200:
                    with self._state_lock:
                        self._arduino_baudrate = baud
            except ValueError:
                pass

        if broadcast:
            self._schedule_ws_broadcast()
