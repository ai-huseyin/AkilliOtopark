"""Arduino UNO R3 serial communication bridge and hardware simulator."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import logging
import math
import threading
import time
from typing import Any, Literal

import serial
from serial import SerialException
from serial.tools import list_ports

logger = logging.getLogger(__name__)

BarrierState = Literal["OPEN", "CLOSED", "MOVING", "UNKNOWN"]
BridgeMode = Literal["serial", "simulated"]

VALID_BARRIER_STATES: frozenset[str] = frozenset({"OPEN", "CLOSED", "MOVING", "UNKNOWN"})
GATE_TRIGGER_THRESHOLD_CM = 15.0
MAX_SERIAL_LINE_LENGTH = 512


@dataclass(slots=True)
class HardwareTelemetry:
    """Thread-safe snapshot of Arduino/simulator hardware state."""

    dist_cm: float | None
    barrier: BarrierState
    gate_trigger: bool
    free_slots: int
    total_slots: int
    led_green: bool
    led_red: bool
    lcd_line1: str
    lcd_line2: str
    buzzer_last: str | None
    mode: BridgeMode
    connected: bool
    port: str | None
    last_updated: str
    last_error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize telemetry to a JSON-compatible dictionary."""
        return asdict(self)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def format_lcd_lines(free: int, total: int, barrier: str) -> tuple[str, str]:
    """Format 16x2 LCD lines matching Arduino firmware display rules."""
    safe_total = max(1, min(99, int(total)))
    safe_free = max(0, min(safe_total, int(free)))

    line1 = f"AI-PARK  BOS:{safe_free}/{safe_total}"[:16].ljust(16)
    if safe_free <= 0:
        line2 = "DURUM: DOLU".ljust(16)
    elif barrier == "OPEN":
        line2 = "BARIYER: ACIK".ljust(16)
    else:
        line2 = "DURUM: ACIK".ljust(16)
    return line1, line2


def parse_telemetry_line(raw_line: str) -> dict[str, Any] | None:
    """Parse a single newline-delimited JSON telemetry line from Arduino.

    Returns a normalized dict with ``dist_cm``, ``barrier``, and ``gate_trigger``
    or ``None`` if the line is empty, oversized, partial, or malformed. Never raises.
    """
    if not isinstance(raw_line, str):
        return None
    if len(raw_line) > MAX_SERIAL_LINE_LENGTH:
        return None
    cleaned = raw_line.strip()
    if not cleaned or not cleaned.startswith("{") or not cleaned.endswith("}"):
        return None

    try:
        payload = json.loads(cleaned)
    except (json.JSONDecodeError, TypeError, ValueError):
        return None

    if not isinstance(payload, dict):
        return None

    raw_dist = payload.get("dist_cm")
    dist_cm: float | None = None
    if isinstance(raw_dist, (int, float)) and not isinstance(raw_dist, bool):
        if math.isfinite(raw_dist) and 0.0 <= float(raw_dist) <= 1000.0:
            dist_cm = round(float(raw_dist), 2)

    raw_barrier = payload.get("barrier")
    barrier: BarrierState = "UNKNOWN"
    if isinstance(raw_barrier, str):
        upper_barrier = raw_barrier.strip().upper()
        if upper_barrier in VALID_BARRIER_STATES:
            barrier = upper_barrier  # type: ignore[assignment]

    raw_trigger = payload.get("gate_trigger")
    if isinstance(raw_trigger, bool):
        gate_trigger = raw_trigger
    elif dist_cm is not None:
        gate_trigger = dist_cm <= GATE_TRIGGER_THRESHOLD_CM
    else:
        gate_trigger = False

    if dist_cm is None and barrier == "UNKNOWN":
        return None

    return {
        "dist_cm": dist_cm,
        "barrier": barrier,
        "gate_trigger": gate_trigger,
    }


def list_serial_ports() -> list[dict[str, str]]:
    """Return available serial ports on the host system."""
    try:
        ports = list_ports.comports()
    except Exception as exc:
        logger.warning("Failed to enumerate serial ports", extra={"error": str(exc)})
        return []

    return [
        {
            "device": str(port.device),
            "description": str(port.description or ""),
            "hwid": str(port.hwid or ""),
        }
        for port in ports
    ]


class BaseHardwareBridge(ABC):
    """Abstract interface for Arduino hardware and simulated bridges."""

    @abstractmethod
    def connect(self) -> bool:
        """Establish connection to the hardware or simulator."""

    @abstractmethod
    def disconnect(self) -> None:
        """Close connection and release background resources."""

    @abstractmethod
    def send_status(
        self,
        free: int,
        total: int,
        barrier: str | None = None,
        buzzer: str | None = None,
    ) -> bool:
        """Send parking capacity, barrier, and buzzer status to the controller."""

    @abstractmethod
    def open_barrier(self) -> bool:
        """Request opening the entry barrier (rejected when parking is full)."""

    @abstractmethod
    def close_barrier(self) -> bool:
        """Close the entry barrier."""

    @abstractmethod
    def get_telemetry(self) -> HardwareTelemetry:
        """Return the latest hardware telemetry snapshot."""


class SimulatedArduinoBridge(BaseHardwareBridge):
    """In-memory Arduino UNO R3 simulator for hardware-free operation."""

    def __init__(
        self,
        total_slots: int = 4,
        initial_free: int = 4,
        initial_dist_cm: float = 85.0,
    ) -> None:
        self._lock = threading.Lock()
        self._total_slots = max(1, min(99, total_slots))
        self._free_slots = max(0, min(self._total_slots, initial_free))
        self._dist_cm = max(2.0, min(400.0, float(initial_dist_cm)))
        self._barrier: BarrierState = "CLOSED"
        self._buzzer_last: str | None = None
        self._connected = False
        self._last_updated = _utc_now_iso()

    def connect(self) -> bool:
        with self._lock:
            self._connected = True
            self._last_updated = _utc_now_iso()
            logger.info("SimulatedArduinoBridge connected")
            return True

    def disconnect(self) -> None:
        with self._lock:
            self._connected = False
            self._last_updated = _utc_now_iso()
            logger.info("SimulatedArduinoBridge disconnected")

    def set_simulated_distance(self, dist_cm: float) -> None:
        """Update simulated HC-SR04 ultrasonic distance in centimeters."""
        with self._lock:
            self._dist_cm = round(max(2.0, min(400.0, float(dist_cm))), 2)
            self._last_updated = _utc_now_iso()

    def send_status(
        self,
        free: int,
        total: int,
        barrier: str | None = None,
        buzzer: str | None = None,
    ) -> bool:
        with self._lock:
            safe_total = max(1, min(99, int(total)))
            safe_free = max(0, min(safe_total, int(free)))
            self._total_slots = safe_total
            self._free_slots = safe_free

            accepted = True
            if barrier is not None:
                requested = barrier.strip().upper()
                if requested == "OPEN":
                    if safe_free <= 0:
                        self._barrier = "CLOSED"
                        self._buzzer_last = "DENY"
                        accepted = False
                    else:
                        self._barrier = "OPEN"
                elif requested == "CLOSED":
                    self._barrier = "CLOSED"
            elif safe_free <= 0 and self._barrier == "OPEN":
                self._barrier = "CLOSED"

            if buzzer is not None and accepted:
                self._buzzer_last = buzzer.strip().upper()

            self._last_updated = _utc_now_iso()
            return accepted

    def open_barrier(self) -> bool:
        with self._lock:
            if self._free_slots <= 0:
                self._barrier = "CLOSED"
                self._buzzer_last = "DENY"
                self._last_updated = _utc_now_iso()
                return False
            self._barrier = "OPEN"
            self._buzzer_last = "BEEP"
            self._last_updated = _utc_now_iso()
            return True

    def close_barrier(self) -> bool:
        with self._lock:
            self._barrier = "CLOSED"
            self._last_updated = _utc_now_iso()
            return True

    def get_telemetry(self) -> HardwareTelemetry:
        with self._lock:
            led_green = self._free_slots > 0
            led_red = self._free_slots <= 0
            lcd_line1, lcd_line2 = format_lcd_lines(
                self._free_slots, self._total_slots, self._barrier
            )
            return HardwareTelemetry(
                dist_cm=self._dist_cm,
                barrier=self._barrier,
                gate_trigger=self._dist_cm <= GATE_TRIGGER_THRESHOLD_CM,
                free_slots=self._free_slots,
                total_slots=self._total_slots,
                led_green=led_green,
                led_red=led_red,
                lcd_line1=lcd_line1,
                lcd_line2=lcd_line2,
                buzzer_last=self._buzzer_last,
                mode="simulated",
                connected=self._connected,
                port=None,
                last_updated=self._last_updated,
                last_error=None,
            )


class SerialArduinoBridge(BaseHardwareBridge):
    """PySerial-backed Arduino bridge with background reader and simulator fallback."""

    def __init__(
        self,
        port: str = "COM3",
        baudrate: int = 9600,
        timeout: float = 0.5,
        total_slots: int = 4,
        fallback_to_simulator: bool = True,
        serial_factory: Any = None,
    ) -> None:
        self._port = port
        self._baudrate = baudrate
        self._timeout = timeout
        self._fallback_to_simulator = fallback_to_simulator
        self._serial_factory = serial_factory or serial.Serial

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._reader_thread: threading.Thread | None = None
        self._serial: Any = None

        self._simulator: SimulatedArduinoBridge | None = None
        self._total_slots = max(1, min(99, total_slots))
        self._free_slots = self._total_slots
        self._dist_cm: float | None = None
        self._barrier: BarrierState = "CLOSED"
        self._gate_trigger = False
        self._buzzer_last: str | None = None
        self._connected = False
        self._last_updated = _utc_now_iso()
        self._last_error: str | None = None

    def _activate_fallback(self, reason: str) -> bool:
        if not self._fallback_to_simulator:
            self._connected = False
            self._last_error = reason
            self._last_updated = _utc_now_iso()
            return False

        if self._simulator is None:
            self._simulator = SimulatedArduinoBridge(
                total_slots=self._total_slots,
                initial_free=self._free_slots,
            )
            self._simulator.connect()
        self._connected = False
        self._last_error = reason
        self._last_updated = _utc_now_iso()
        logger.warning(
            "SerialArduinoBridge fell back to simulator",
            extra={"port": self._port, "reason": reason},
        )
        return True

    def connect(self) -> bool:
        with self._lock:
            if self._serial is not None and getattr(self._serial, "is_open", False):
                return True

            try:
                ser = self._serial_factory(
                    port=self._port,
                    baudrate=self._baudrate,
                    timeout=self._timeout,
                )
            except (SerialException, OSError, ValueError) as exc:
                return self._activate_fallback(f"Serial open failed: {exc}")

            self._serial = ser
            self._simulator = None
            self._connected = True
            self._last_error = None
            self._last_updated = _utc_now_iso()

            self._stop_event.clear()
            self._reader_thread = threading.Thread(
                target=self._read_loop,
                name="arduino-serial-reader",
                daemon=True,
            )
            self._reader_thread.start()
            logger.info(
                "SerialArduinoBridge connected",
                extra={"port": self._port, "baudrate": self._baudrate},
            )
            return True

    def disconnect(self) -> None:
        self._stop_event.set()
        thread = self._reader_thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=1.5)
        self._reader_thread = None

        with self._lock:
            if self._serial is not None:
                try:
                    self._serial.close()
                except Exception:
                    pass
                self._serial = None
            if self._simulator is not None:
                self._simulator.disconnect()
            self._connected = False
            self._last_updated = _utc_now_iso()

    def _read_loop(self) -> None:
        while not self._stop_event.is_set():
            ser = self._serial
            if ser is None:
                break
            try:
                try:
                    raw_bytes = ser.readline(MAX_SERIAL_LINE_LENGTH + 1)
                except TypeError:
                    raw_bytes = ser.readline()
            except (SerialException, OSError) as exc:
                with self._lock:
                    try:
                        ser.close()
                    except Exception:
                        pass
                    self._serial = None
                    self._activate_fallback(f"Serial read failed: {exc}")
                break
            except Exception as exc:
                logger.warning("Unexpected serial read error", extra={"error": str(exc)})
                time.sleep(0.05)
                continue

            if not raw_bytes:
                continue

            if isinstance(raw_bytes, bytes):
                if len(raw_bytes) > MAX_SERIAL_LINE_LENGTH:
                    logger.warning("Discarded oversized serial telemetry line")
                    continue
                line = raw_bytes.decode("utf-8", errors="ignore")
            else:
                line = str(raw_bytes)
                if len(line) > MAX_SERIAL_LINE_LENGTH:
                    logger.warning("Discarded oversized serial telemetry line")
                    continue

            parsed = parse_telemetry_line(line)
            if parsed is None:
                continue

            with self._lock:
                if parsed["dist_cm"] is not None:
                    self._dist_cm = parsed["dist_cm"]
                if parsed["barrier"] != "UNKNOWN":
                    self._barrier = parsed["barrier"]
                self._gate_trigger = parsed["gate_trigger"]
                self._last_updated = _utc_now_iso()

    def _write_command(self, payload: dict[str, Any]) -> bool:
        ser = self._serial
        if ser is None or not getattr(ser, "is_open", True):
            return False

        encoded = (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")
        try:
            ser.write(encoded)
            if hasattr(ser, "flush"):
                ser.flush()
            return True
        except (SerialException, OSError) as exc:
            try:
                ser.close()
            except Exception:
                pass
            self._serial = None
            self._activate_fallback(f"Serial write failed: {exc}")
            return False

    def send_status(
        self,
        free: int,
        total: int,
        barrier: str | None = None,
        buzzer: str | None = None,
    ) -> bool:
        with self._lock:
            if self._simulator is not None and not self._connected:
                return self._simulator.send_status(free, total, barrier=barrier, buzzer=buzzer)

            safe_total = max(1, min(99, int(total)))
            safe_free = max(0, min(safe_total, int(free)))
            self._total_slots = safe_total
            self._free_slots = safe_free

            accepted = True
            target_barrier: str | None = None
            effective_buzzer = buzzer.strip().upper() if isinstance(buzzer, str) else None

            if barrier is not None:
                requested = barrier.strip().upper()
                if requested == "OPEN":
                    if safe_free <= 0:
                        target_barrier = "CLOSED"
                        self._barrier = "CLOSED"
                        effective_buzzer = "DENY"
                        accepted = False
                    else:
                        target_barrier = "OPEN"
                        self._barrier = "OPEN"
                elif requested == "CLOSED":
                    target_barrier = "CLOSED"
                    self._barrier = "CLOSED"
            elif safe_free <= 0 and self._barrier == "OPEN":
                target_barrier = "CLOSED"
                self._barrier = "CLOSED"

            cmd_payload: dict[str, Any] = {
                "cmd": "SET_STATUS",
                "free": safe_free,
                "total": safe_total,
            }
            if target_barrier is not None:
                cmd_payload["barrier"] = target_barrier
            if effective_buzzer is not None:
                cmd_payload["buzzer"] = effective_buzzer
                self._buzzer_last = effective_buzzer

            wrote = self._write_command(cmd_payload)
            if not wrote and self._simulator is not None:
                return self._simulator.send_status(free, total, barrier=barrier, buzzer=buzzer)

            self._last_updated = _utc_now_iso()
            return accepted and wrote

    def open_barrier(self) -> bool:
        with self._lock:
            if self._simulator is not None and not self._connected:
                return self._simulator.open_barrier()

            if self._free_slots <= 0:
                self._barrier = "CLOSED"
                self._buzzer_last = "DENY"
                self._write_command(
                    {
                        "cmd": "SET_STATUS",
                        "free": self._free_slots,
                        "total": self._total_slots,
                        "barrier": "CLOSED",
                        "buzzer": "DENY",
                    }
                )
                self._last_updated = _utc_now_iso()
                return False

            self._barrier = "OPEN"
            self._buzzer_last = "BEEP"
            wrote = self._write_command(
                {
                    "cmd": "SET_STATUS",
                    "free": self._free_slots,
                    "total": self._total_slots,
                    "barrier": "OPEN",
                    "buzzer": "BEEP",
                }
            )
            if not wrote and self._simulator is not None:
                return self._simulator.open_barrier()

            self._last_updated = _utc_now_iso()
            return wrote

    def close_barrier(self) -> bool:
        with self._lock:
            if self._simulator is not None and not self._connected:
                return self._simulator.close_barrier()

            self._barrier = "CLOSED"
            wrote = self._write_command(
                {
                    "cmd": "SET_STATUS",
                    "free": self._free_slots,
                    "total": self._total_slots,
                    "barrier": "CLOSED",
                }
            )
            if not wrote and self._simulator is not None:
                return self._simulator.close_barrier()

            self._last_updated = _utc_now_iso()
            return wrote

    def get_telemetry(self) -> HardwareTelemetry:
        with self._lock:
            if self._simulator is not None and not self._connected:
                sim_tel = self._simulator.get_telemetry()
                sim_tel.last_error = self._last_error
                return sim_tel

            led_green = self._free_slots > 0
            led_red = self._free_slots <= 0
            lcd_line1, lcd_line2 = format_lcd_lines(
                self._free_slots, self._total_slots, self._barrier
            )
            return HardwareTelemetry(
                dist_cm=self._dist_cm,
                barrier=self._barrier,
                gate_trigger=self._gate_trigger,
                free_slots=self._free_slots,
                total_slots=self._total_slots,
                led_green=led_green,
                led_red=led_red,
                lcd_line1=lcd_line1,
                lcd_line2=lcd_line2,
                buzzer_last=self._buzzer_last,
                mode="serial",
                connected=self._connected,
                port=self._port,
                last_updated=self._last_updated,
                last_error=self._last_error,
            )


def create_hardware_bridge(
    port: str = "COM3",
    baudrate: int = 9600,
    demo_mode: bool = True,
    total_slots: int = 4,
) -> BaseHardwareBridge:
    """Create the appropriate hardware bridge for the current configuration."""
    normalized_port = (port or "").strip()
    if demo_mode or not normalized_port or normalized_port.upper() == "SIMULATED":
        return SimulatedArduinoBridge(total_slots=total_slots)
    return SerialArduinoBridge(
        port=normalized_port,
        baudrate=baudrate,
        total_slots=total_slots,
        fallback_to_simulator=True,
    )
