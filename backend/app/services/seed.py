"""Idempotent initial database seeding for parking spots and system settings."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import PARKING_SLOTS, get_settings
from app.models.parking import ParkingSpot
from app.models.system import SystemSetting


def _default_settings_rows() -> list[tuple[str, str, str]]:
    """Build default system settings derived from runtime configuration."""
    settings = get_settings()
    return [
        ("camera_source_type", settings.camera_source_type, "string"),
        ("camera_source_url", settings.camera_source_url, "string"),
        ("confidence_threshold", "0.65", "float"),
        ("occupancy_threshold", "0.22", "float"),
        ("debounce_frames", "5", "int"),
        ("camera_analysis_fps", str(settings.camera_analysis_fps), "int"),
        ("demo_mode", "true" if settings.demo_mode else "false", "bool"),
        ("hardware_mode", "simulated" if settings.demo_mode else "serial", "string"),
        ("arduino_port", settings.arduino_port, "string"),
        ("arduino_baudrate", str(settings.arduino_baudrate), "int"),
        ("ultrasonic_threshold_cm", "15.0", "float"),
        ("buzzer_enabled", "true", "bool"),
        ("theme", "dark", "string"),
        ("ui_density", "comfortable", "string"),
        ("total_capacity", str(settings.total_capacity), "int"),
        ("barrier_auto_close_seconds", "5", "int"),
    ]


def seed_initial_data(db: Session) -> dict[str, int]:
    """Idempotently seed P1..P4 parking spots and default system settings."""
    existing_codes = set(db.scalars(select(ParkingSpot.code)).all())
    spots_created = 0
    for index, code in enumerate(PARKING_SLOTS, start=1):
        if code not in existing_codes:
            db.add(
                ParkingSpot(
                    code=code,
                    name=f"Park Yeri {index}",
                    is_occupied=False,
                    confidence=0.0,
                    roi_polygon_json="[]",
                )
            )
            spots_created += 1

    existing_keys = set(db.scalars(select(SystemSetting.key)).all())
    settings_created = 0
    for key, value, value_type in _default_settings_rows():
        if key not in existing_keys:
            db.add(
                SystemSetting(
                    key=key,
                    value=value,
                    value_type=value_type,
                )
            )
            settings_created += 1

    if spots_created or settings_created:
        db.commit()

    return {
        "spots_created": spots_created,
        "settings_created": settings_created,
    }
