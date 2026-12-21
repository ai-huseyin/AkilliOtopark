"""Unit tests for Arduino serial bridge, protocol parser, and simulator."""

from __future__ import annotations

import json
import queue
import time
from typing import Any

from serial import SerialException

from app.services.hardware.arduino_bridge import (
    SerialArduinoBridge,
    SimulatedArduinoBridge,
    create_hardware_bridge,
    format_lcd_lines,
    list_serial_ports,
    parse_telemetry_line,
)


class _FakeSerial:
    """In-memory fake pyserial.Serial object for deterministic testing."""

    def __init__(self, lines: list[bytes] | None = None, fail_write: bool = False) -> None:
        self.is_open = True
        self._rx_queue: queue.Queue[bytes | Exception] = queue.Queue()
        for item in lines or []:
            self._rx_queue.put(item)
        self.written: list[bytes] = []
        self.fail_write = fail_write

    def push_line(self, item: bytes | Exception) -> None:
        self._rx_queue.put(item)

    def readline(self) -> bytes:
        try:
            item = self._rx_queue.get(timeout=0.05)
        except queue.Empty:
            return b""
        if isinstance(item, Exception):
            raise item
        return item

    def write(self, data: bytes) -> int:
        if self.fail_write:
            raise SerialException("Simulated write failure")
        self.written.append(data)
        return len(data)

    def flush(self) -> None:
        return None

    def close(self) -> None:
        self.is_open = False


def test_parse_telemetry_line_valid() -> None:
    parsed = parse_telemetry_line('{"dist_cm": 14.2, "barrier": "CLOSED", "gate_trigger": true}\n')
    assert parsed is not None
    assert parsed["dist_cm"] == 14.2
    assert parsed["barrier"] == "CLOSED"
    assert parsed["gate_trigger"] is True


def test_parse_telemetry_line_resilient_to_malformed_inputs() -> None:
    malformed_inputs: list[Any] = [
        "",
        "   \r\n",
        "{",
        '{"dist_cm": 14.',
        '{"dist_cm": "not_a_number"}',
        "[1, 2, 3]",
        '"just a string"',
        '{"dist_cm": -5, "barrier": "INVALID"}',
        '{"dist_cm": 99999, "barrier": "UNKNOWN"}',
        None,
    ]
    for raw in malformed_inputs:
        assert parse_telemetry_line(raw) is None


def test_format_lcd_lines_exact_16_chars() -> None:
    line1, line2 = format_lcd_lines(free=2, total=4, barrier="CLOSED")
    assert len(line1) == 16
    assert len(line2) == 16
    assert line1.startswith("AI-PARK  BOS:2/4")
    assert line2.startswith("DURUM: ACIK")

    full_l1, full_l2 = format_lcd_lines(free=0, total=4, barrier="OPEN")
    assert full_l1.startswith("AI-PARK  BOS:0/4")
    assert full_l2.startswith("DURUM: DOLU")


def test_simulated_bridge_barrier_and_capacity_lock() -> None:
    sim = SimulatedArduinoBridge(total_slots=4, initial_free=2)
    assert sim.connect() is True

    tel = sim.get_telemetry()
    assert tel.mode == "simulated"
    assert tel.connected is True
    assert tel.led_green is True
    assert tel.led_red is False
    assert tel.barrier == "CLOSED"

    assert sim.open_barrier() is True
    assert sim.get_telemetry().barrier == "OPEN"
    assert sim.close_barrier() is True
    assert sim.get_telemetry().barrier == "CLOSED"

    # Capacity = 0 locks barrier and rejects open requests
    assert sim.send_status(free=0, total=4) is True
    full_tel = sim.get_telemetry()
    assert full_tel.led_green is False
    assert full_tel.led_red is True
    assert full_tel.lcd_line2.startswith("DURUM: DOLU")

    assert sim.open_barrier() is False
    assert sim.get_telemetry().barrier == "CLOSED"
    assert sim.get_telemetry().buzzer_last == "DENY"

    # Explicit OPEN command while full must also be rejected
    assert sim.send_status(free=0, total=4, barrier="OPEN") is False
    assert sim.get_telemetry().barrier == "CLOSED"

    # Distance trigger simulation
    sim.set_simulated_distance(10.5)
    assert sim.get_telemetry().gate_trigger is True
    sim.set_simulated_distance(80.0)
    assert sim.get_telemetry().gate_trigger is False

    sim.disconnect()
    assert sim.get_telemetry().connected is False


def test_simulated_bridge_auto_closes_when_full() -> None:
    sim = SimulatedArduinoBridge(total_slots=4, initial_free=1)
    sim.connect()
    assert sim.open_barrier() is True
    assert sim.get_telemetry().barrier == "OPEN"

    sim.send_status(free=0, total=4)
    assert sim.get_telemetry().barrier == "CLOSED"


def test_serial_bridge_falls_back_to_simulator_when_port_unavailable() -> None:
    def failing_factory(**_kwargs: Any) -> Any:
        raise SerialException("Port COM99 not found")

    bridge = SerialArduinoBridge(
        port="COM99",
        baudrate=9600,
        fallback_to_simulator=True,
        serial_factory=failing_factory,
    )
    assert bridge.connect() is True

    tel = bridge.get_telemetry()
    assert tel.mode == "simulated"
    assert tel.last_error is not None
    assert "Port COM99 not found" in tel.last_error
    assert bridge.open_barrier() is True
    assert bridge.get_telemetry().barrier == "OPEN"
    bridge.disconnect()


def test_serial_bridge_reads_telemetry_and_survives_corrupt_lines() -> None:
    fake_ser = _FakeSerial(
        lines=[
            b'{"dist_cm": 50.0, "barrier": "CLOSED", "gate_trigger": false}\n',
            b'{"dist_cm": 12.',  # partial/corrupt line
            b"GARBAGE_NOISE\n",
            b'{"dist_cm": 11.4, "barrier": "CLOSED", "gate_trigger": true}\n',
        ]
    )

    bridge = SerialArduinoBridge(
        port="COM3",
        baudrate=9600,
        serial_factory=lambda **_kw: fake_ser,
    )
    assert bridge.connect() is True

    deadline = time.monotonic() + 1.5
    while time.monotonic() < deadline:
        tel = bridge.get_telemetry()
        if tel.dist_cm == 11.4 and tel.gate_trigger is True:
            break
        time.sleep(0.02)

    tel = bridge.get_telemetry()
    assert tel.mode == "serial"
    assert tel.connected is True
    assert tel.dist_cm == 11.4
    assert tel.gate_trigger is True

    # Open barrier when space available
    assert bridge.open_barrier() is True
    last_cmd = json.loads(fake_ser.written[-1].decode("utf-8"))
    assert last_cmd["cmd"] == "SET_STATUS"
    assert last_cmd["barrier"] == "OPEN"

    # Capacity=0 lock on serial bridge
    assert bridge.send_status(free=0, total=4) is True
    assert bridge.open_barrier() is False
    deny_cmd = json.loads(fake_ser.written[-1].decode("utf-8"))
    assert deny_cmd["barrier"] == "CLOSED"
    assert deny_cmd["buzzer"] == "DENY"

    bridge.disconnect()


def test_serial_bridge_handles_mid_run_disconnect_gracefully() -> None:
    fake_ser = _FakeSerial(
        lines=[
            b'{"dist_cm": 25.0, "barrier": "CLOSED", "gate_trigger": false}\n',
            SerialException("USB cable unplugged"),
        ]
    )
    bridge = SerialArduinoBridge(
        port="COM3",
        baudrate=9600,
        fallback_to_simulator=True,
        serial_factory=lambda **_kw: fake_ser,
    )
    assert bridge.connect() is True

    deadline = time.monotonic() + 1.5
    while time.monotonic() < deadline:
        tel = bridge.get_telemetry()
        if tel.mode == "simulated" and tel.last_error is not None:
            break
        time.sleep(0.02)

    tel = bridge.get_telemetry()
    assert tel.mode == "simulated"
    assert "USB cable unplugged" in (tel.last_error or "")
    bridge.disconnect()


def test_create_hardware_bridge_and_list_ports() -> None:
    sim = create_hardware_bridge(port="COM3", demo_mode=True, total_slots=4)
    assert isinstance(sim, SimulatedArduinoBridge)

    serial_bridge = create_hardware_bridge(port="COM3", demo_mode=False, total_slots=4)
    assert isinstance(serial_bridge, SerialArduinoBridge)

    ports = list_serial_ports()
    assert isinstance(ports, list)
