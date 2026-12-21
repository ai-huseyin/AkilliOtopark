"""Unit tests for database engine, ORM models, schemas, seed, and repository CRUD."""

from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import create_db_engine, init_db
from app.schemas.parking import (
    OccupancyLogCreate,
    ParkingSpotCreate,
    ParkingSpotOut,
    ParkingSpotUpdate,
)
from app.schemas.system import (
    NotificationCreate,
    NotificationOut,
    SystemSettingCreate,
    TelemetrySnapshotCreate,
)
from app.services.repository import (
    create_notification,
    create_occupancy_log,
    create_telemetry_snapshot,
    get_parking_spot_by_code,
    get_setting,
    list_notifications,
    list_occupancy_logs,
    list_parking_spots,
    list_telemetry_snapshots,
    mark_notification_read,
    update_parking_spot,
    upsert_setting,
)
from app.services.seed import seed_initial_data


@pytest.fixture()
def db_session(tmp_path: Path) -> Session:
    """Create an isolated file-based SQLite DB with WAL mode and initialized schema."""
    db_file = tmp_path / "test_aipark.db"
    test_engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(test_engine)
    testing_session_local = sessionmaker(
        bind=test_engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    session = testing_session_local()
    try:
        yield session
    finally:
        session.close()
        test_engine.dispose()


def test_sqlite_wal_mode_and_tables_created(db_session: Session) -> None:
    """SQLite must enable WAL mode, foreign keys, and create all 5 ORM tables."""
    journal_mode = db_session.execute(text("PRAGMA journal_mode;")).scalar_one()
    foreign_keys = db_session.execute(text("PRAGMA foreign_keys;")).scalar_one()

    assert str(journal_mode).lower() == "wal"
    assert foreign_keys == 1

    table_names = set(inspect(db_session.get_bind()).get_table_names())
    assert {
        "parking_spots",
        "occupancy_logs",
        "system_settings",
        "notifications",
        "telemetry_snapshots",
    }.issubset(table_names)


def test_seed_initial_data_is_idempotent(db_session: Session) -> None:
    """Seeding creates P1..P4 and default settings once, then skips duplicates."""
    first = seed_initial_data(db_session)
    assert first["spots_created"] == 4
    assert first["settings_created"] >= 5

    second = seed_initial_data(db_session)
    assert second["spots_created"] == 0
    assert second["settings_created"] == 0

    spots = list_parking_spots(db_session)
    assert [spot.code for spot in spots] == ["P1", "P2", "P3", "P4"]


def test_parking_spot_and_occupancy_log_crud(db_session: Session) -> None:
    """Parking spots can be updated and occupancy logs queried via ORM."""
    seed_initial_data(db_session)

    updated = update_parking_spot(
        db_session,
        "P2",
        ParkingSpotUpdate(is_occupied=True, confidence=0.94),
    )
    assert updated is not None
    assert updated.is_occupied is True
    assert updated.confidence == pytest.approx(0.94)
    assert updated.last_changed_at is not None

    spot_out = ParkingSpotOut.model_validate(updated)
    assert spot_out.code == "P2"

    log = create_occupancy_log(
        db_session,
        OccupancyLogCreate(
            spot_code="P2",
            event_type="ENTER",
            occupied_count=1,
            duration_seconds=None,
            source="CAMERA",
        ),
    )
    assert log.id is not None

    logs = list_occupancy_logs(db_session, spot_code="P2")
    assert len(logs) == 1
    assert logs[0].event_type == "ENTER"
    assert get_parking_spot_by_code(db_session, "P2") is not None


def test_occupancy_log_enforces_foreign_key(db_session: Session) -> None:
    """Inserting an occupancy log for a nonexistent spot must fail FK check."""
    with pytest.raises(IntegrityError):
        create_occupancy_log(
            db_session,
            OccupancyLogCreate(
                spot_code="P1",
                event_type="ENTER",
                occupied_count=1,
                source="DEMO",
            ),
        )
    db_session.rollback()


def test_settings_notifications_and_telemetry_crud(db_session: Session) -> None:
    """SystemSetting, Notification, and TelemetrySnapshot CRUD operations work."""
    seed_initial_data(db_session)

    setting = upsert_setting(
        db_session,
        SystemSettingCreate(key="theme", value="light", value_type="string"),
    )
    assert setting.value == "light"
    fetched = get_setting(db_session, "theme")
    assert fetched is not None and fetched.value == "light"

    notif = create_notification(
        db_session,
        NotificationCreate(
            level="WARNING",
            category="BARRIER",
            title="Obstacle Detected",
            message="Ultrasonic sensor detected vehicle under barrier.",
        ),
    )
    assert notif.is_read is False
    assert len(list_notifications(db_session, unread_only=True)) == 1

    marked = mark_notification_read(db_session, notif.id, is_read=True)
    assert marked is not None and marked.is_read is True
    assert NotificationOut.model_validate(marked).is_read is True
    assert len(list_notifications(db_session, unread_only=True)) == 0

    snapshot = create_telemetry_snapshot(
        db_session,
        TelemetrySnapshotCreate(
            occupied_count=2,
            free_count=2,
            barrier_state="CLOSED",
            ultrasonic_cm=142.5,
            fps=14.8,
        ),
    )
    snapshots = list_telemetry_snapshots(db_session)
    assert len(snapshots) == 1
    assert snapshots[0].id == snapshot.id
    assert snapshots[0].occupied_count == 2


def test_pydantic_schemas_forbid_extra_fields() -> None:
    """Input schemas with extra='forbid' must reject unexpected fields."""
    with pytest.raises(ValidationError):
        ParkingSpotCreate(
            code="P1",
            name="Park Yeri 1",
            unexpected_field="boom",  # type: ignore[call-arg]
        )

    with pytest.raises(ValidationError):
        ParkingSpotUpdate(confidence=1.5)

    with pytest.raises(ValidationError):
        OccupancyLogCreate(
            spot_code="P9",  # type: ignore[arg-type]
            event_type="ENTER",
            occupied_count=1,
            source="CAMERA",
        )
