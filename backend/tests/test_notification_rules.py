"""Unit and API tests for NotificationRulesEngine and notification endpoints."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.database import SessionLocal, create_db_engine, init_db
from app.main import app
from app.schemas.system import NotificationCreate
from app.services import repository
from app.services.notifications import NotificationRulesEngine


class FakeClock:
    """Deterministic monotonic clock for cooldown and timeout tests."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> float:
        self.now += seconds
        return self.now


@pytest.fixture()
def db_session(tmp_path: Path) -> Session:
    """Create an isolated SQLite session for rules engine tests."""
    db_file = tmp_path / "test_rules.db"
    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def test_capacity_full_and_available_rules_with_cooldown(db_session: Session) -> None:
    """CAPACITY_FULL (CRITICAL) and CAPACITY_AVAILABLE (INFO) respect per-rule cooldown."""
    clock = FakeClock()
    engine = NotificationRulesEngine(
        cooldowns={"CAPACITY_FULL": 60.0, "CAPACITY_AVAILABLE": 60.0},
        time_fn=clock,
        initial_is_full=False,
    )

    # 1. Lot becomes full -> CRITICAL notification emitted
    created_full = engine.evaluate_capacity(db_session, free_count=0, total_capacity=4)
    assert len(created_full) == 1
    assert created_full[0].level == "CRITICAL"
    assert created_full[0].category == "capacity"

    # 2. Staying full does not emit again
    assert engine.evaluate_capacity(db_session, free_count=0, total_capacity=4) == []

    # 3. Spot opens -> INFO notification emitted
    clock.advance(5.0)
    created_avail = engine.evaluate_capacity(db_session, free_count=1, total_capacity=4)
    assert len(created_avail) == 1
    assert created_avail[0].level == "INFO"
    assert created_avail[0].category == "capacity"

    # 4. Oscillates back to full within 60s cooldown -> suppressed
    clock.advance(10.0)
    assert engine.evaluate_capacity(db_session, free_count=0, total_capacity=4) == []

    # 5. Opens again within 60s cooldown -> suppressed
    clock.advance(5.0)
    assert engine.evaluate_capacity(db_session, free_count=1, total_capacity=4) == []

    # 6. After cooldown expires -> CAPACITY_FULL triggers again
    clock.advance(60.0)
    created_full_again = engine.evaluate_capacity(
        db_session, free_count=0, total_capacity=4
    )
    assert len(created_full_again) == 1
    assert created_full_again[0].level == "CRITICAL"


def test_camera_disconnected_rule_timeout_reset_and_cooldown(db_session: Session) -> None:
    """CAMERA_DISCONNECTED fires only after disconnect threshold and respects cooldown."""
    clock = FakeClock()
    engine = NotificationRulesEngine(
        cooldowns={"CAMERA_DISCONNECTED": 120.0},
        camera_disconnect_timeout_sec=10.0,
        time_fn=clock,
    )

    # Connected -> nothing
    assert engine.evaluate_camera_health(db_session, True) is None

    # First disconnect tick starts timer -> nothing yet
    assert engine.evaluate_camera_health(db_session, False) is None

    # 5s later (still below 10s threshold) -> nothing
    clock.advance(5.0)
    assert engine.evaluate_camera_health(db_session, False) is None

    # 5s more (total 10s) -> WARNING emitted
    clock.advance(5.0)
    notif = engine.evaluate_camera_health(db_session, False)
    assert notif is not None
    assert notif.level == "WARNING"
    assert notif.category == "camera"

    # Still disconnected within 120s cooldown -> suppressed
    clock.advance(30.0)
    assert engine.evaluate_camera_health(db_session, False) is None

    # Reconnected -> resets disconnect timer
    assert engine.evaluate_camera_health(db_session, True) is None

    # Disconnects again after cooldown -> needs full 10s timeout again
    clock.advance(100.0)
    assert engine.evaluate_camera_health(db_session, False) is None
    clock.advance(10.0)
    notif_again = engine.evaluate_camera_health(db_session, False)
    assert notif_again is not None
    assert notif_again.level == "WARNING"


def test_barrier_blocked_full_rule_and_cooldown(db_session: Session) -> None:
    """BARRIER_BLOCKED_FULL triggers when free==0 and vehicle is near ultrasonic sensor."""
    clock = FakeClock()
    engine = NotificationRulesEngine(
        cooldowns={"BARRIER_BLOCKED_FULL": 45.0},
        ultrasonic_threshold_cm=15.0,
        time_fn=clock,
    )

    # Free spots available -> no warning even if vehicle is close
    assert (
        engine.evaluate_barrier_blocked(
            db_session, free_count=2, ultrasonic_cm=8.0, gate_trigger=True
        )
        is None
    )

    # Lot full, but no vehicle nearby -> no warning
    assert (
        engine.evaluate_barrier_blocked(
            db_session, free_count=0, ultrasonic_cm=50.0, gate_trigger=False
        )
        is None
    )

    # Lot full and ultrasonic < 15cm -> WARNING emitted
    notif = engine.evaluate_barrier_blocked(
        db_session, free_count=0, ultrasonic_cm=10.5, gate_trigger=True
    )
    assert notif is not None
    assert notif.level == "WARNING"
    assert notif.category == "barrier"

    # Within 45s cooldown -> suppressed
    clock.advance(20.0)
    assert (
        engine.evaluate_barrier_blocked(
            db_session, free_count=0, ultrasonic_cm=9.0, gate_trigger=True
        )
        is None
    )

    # After 45s cooldown -> triggers again
    clock.advance(26.0)
    notif2 = engine.evaluate_barrier_blocked(
        db_session, free_count=0, ultrasonic_cm=9.0, gate_trigger=True
    )
    assert notif2 is not None


def test_notifications_api_level_filter_and_dashboard_unread_count() -> None:
    """GET /api/notifications supports level filter and dashboard reports unread count."""
    token = get_settings().api_token
    headers = {"Authorization": f"Bearer {token}"}

    with TestClient(app) as client:
        with SessionLocal() as db:
            repository.create_notification(
                db,
                NotificationCreate(
                    level="CRITICAL",
                    category="capacity",
                    title="Test Kritik",
                    message="Kritik test mesajı",
                ),
            )
            repository.create_notification(
                db,
                NotificationCreate(
                    level="INFO",
                    category="system",
                    title="Test Bilgi",
                    message="Bilgi test mesajı",
                ),
            )

        crit_resp = client.get("/api/notifications?level=CRITICAL")
        assert crit_resp.status_code == 200
        crit_data = crit_resp.json()
        assert len(crit_data["items"]) >= 1
        assert all(item["level"] == "CRITICAL" for item in crit_data["items"])

        dash_resp = client.get("/api/dashboard/state")
        assert dash_resp.status_code == 200
        assert dash_resp.json()["unread_notifications"] >= 2

        read_all = client.post("/api/notifications/read-all", headers=headers)
        assert read_all.status_code == 200
        assert client.get("/api/dashboard/state").json()["unread_notifications"] == 0
