"""Hardware integration services (Arduino serial bridge and simulator)."""

from app.services.hardware.arduino_bridge import (
    BaseHardwareBridge,
    HardwareTelemetry,
    SerialArduinoBridge,
    SimulatedArduinoBridge,
    create_hardware_bridge,
    list_serial_ports,
    parse_telemetry_line,
)

__all__ = [
    "BaseHardwareBridge",
    "HardwareTelemetry",
    "SerialArduinoBridge",
    "SimulatedArduinoBridge",
    "create_hardware_bridge",
    "list_serial_ports",
    "parse_telemetry_line",
]
