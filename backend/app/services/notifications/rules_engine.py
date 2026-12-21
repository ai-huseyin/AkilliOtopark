"""Automatic event rules engine with per-rule cooldowns for notifications."""

from __future__ import annotations

from dataclasses import dataclass
import threading
import time
from typing import Callable, Literal

from sqlalchemy.orm import Session

from app.models.system import Notification
from app.schemas.system import NotificationCreate, NotificationLevel
from app.services import repository

RuleName = Literal[
    "CAPACITY_FULL",
    "CAPACITY_AVAILABLE",
    "CAMERA_DISCONNECTED",
    "BARRIER_BLOCKED_FULL",
]

DEFAULT_COOLDOWNS: dict[str, float] = {
    "CAPACITY_FULL": 60.0,
    "CAPACITY_AVAILABLE": 60.0,
    "CAMERA_DISCONNECTED": 120.0,
    "BARRIER_BLOCKED_FULL": 45.0,
}


@dataclass(frozen=True, slots=True)
class RuleDefinition:
    """Static metadata for a notification rule."""

    name: RuleName
    level: NotificationLevel
    category: str
    default_cooldown_sec: float


RULES_CATALOG: dict[RuleName, RuleDefinition] = {
    "CAPACITY_FULL": RuleDefinition(
        name="CAPACITY_FULL",
        level="CRITICAL",
        category="capacity",
        default_cooldown_sec=DEFAULT_COOLDOWNS["CAPACITY_FULL"],
    ),
    "CAPACITY_AVAILABLE": RuleDefinition(
        name="CAPACITY_AVAILABLE",
        level="INFO",
        category="capacity",
        default_cooldown_sec=DEFAULT_COOLDOWNS["CAPACITY_AVAILABLE"],
    ),
    "CAMERA_DISCONNECTED": RuleDefinition(
        name="CAMERA_DISCONNECTED",
        level="WARNING",
        category="camera",
        default_cooldown_sec=DEFAULT_COOLDOWNS["CAMERA_DISCONNECTED"],
    ),
    "BARRIER_BLOCKED_FULL": RuleDefinition(
        name="BARRIER_BLOCKED_FULL",
        level="WARNING",
        category="barrier",
        default_cooldown_sec=DEFAULT_COOLDOWNS["BARRIER_BLOCKED_FULL"],
    ),
}


class NotificationRulesEngine:
    """Evaluates parking, camera, and hardware events with anti-spam cooldowns."""

    def __init__(
        self,
        *,
        cooldowns: dict[str, float] | None = None,
        camera_disconnect_timeout_sec: float = 10.0,
        ultrasonic_threshold_cm: float = 15.0,
        time_fn: Callable[[], float] = time.monotonic,
        initial_is_full: bool = False,
    ) -> None:
        self._cooldowns: dict[str, float] = dict(DEFAULT_COOLDOWNS)
        if cooldowns:
            for key, value in cooldowns.items():
                self._cooldowns[key] = max(0.0, float(value))

        self.camera_disconnect_timeout_sec = max(0.0, float(camera_disconnect_timeout_sec))
        self.ultrasonic_threshold_cm = max(0.0, float(ultrasonic_threshold_cm))
        self._time_fn = time_fn

        self._lock = threading.Lock()
        self._last_triggered: dict[str, float] = {}
        self._was_full = bool(initial_is_full)
        self._camera_disconnected_since: float | None = None

    def set_initial_capacity_state(self, free_count: int) -> None:
        """Synchronize initial full/available state from DB on startup."""
        with self._lock:
            self._was_full = free_count <= 0

    def get_cooldown(self, rule_name: str) -> float:
        """Return configured cooldown duration in seconds for a rule."""
        return self._cooldowns.get(rule_name, 60.0)

    def _can_trigger_locked(self, rule_name: str, now: float) -> bool:
        """Check whether cooldown has elapsed for the given rule (lock must be held)."""
        last = self._last_triggered.get(rule_name)
        if last is None:
            return True
        cooldown = self.get_cooldown(rule_name)
        return (now - last) >= cooldown

    def _emit_notification(
        self,
        db: Session,
        *,
        rule_name: RuleName,
        title: str,
        message: str,
    ) -> Notification:
        """Persist a notification for a triggered rule."""
        rule_def = RULES_CATALOG[rule_name]
        return repository.create_notification(
            db,
            NotificationCreate(
                level=rule_def.level,
                category=rule_def.category,
                title=title,
                message=message,
            ),
        )

    def evaluate_capacity(
        self,
        db: Session,
        free_count: int,
        total_capacity: int = 4,
    ) -> list[Notification]:
        """Evaluate CAPACITY_FULL and CAPACITY_AVAILABLE transitions with cooldown."""
        created: list[Notification] = []
        now = self._time_fn()
        pending: tuple[RuleName, str, str] | None = None

        with self._lock:
            if free_count <= 0 and not self._was_full:
                self._was_full = True
                if self._can_trigger_locked("CAPACITY_FULL", now):
                    self._last_triggered["CAPACITY_FULL"] = now
                    pending = (
                        "CAPACITY_FULL",
                        "Otopark Kapasitesi Dolu",
                        f"Tüm {total_capacity} park yeri dolu. Giriş bariyeri güvenlik kilidi aktif.",
                    )
            elif free_count > 0 and self._was_full:
                self._was_full = False
                if self._can_trigger_locked("CAPACITY_AVAILABLE", now):
                    self._last_triggered["CAPACITY_AVAILABLE"] = now
                    pending = (
                        "CAPACITY_AVAILABLE",
                        "Park Yeri Müsait",
                        f"Otoparkta {free_count} boş yer açıldı.",
                    )

        if pending is not None:
            rule_name, title, message = pending
            created.append(
                self._emit_notification(
                    db,
                    rule_name=rule_name,
                    title=title,
                    message=message,
                )
            )
        return created

    def evaluate_camera_health(
        self,
        db: Session,
        camera_connected: bool,
    ) -> Notification | None:
        """Trigger CAMERA_DISCONNECTED if camera stays disconnected past threshold."""
        now = self._time_fn()
        should_emit = False

        with self._lock:
            if camera_connected:
                self._camera_disconnected_since = None
                return None

            if self._camera_disconnected_since is None:
                self._camera_disconnected_since = now
                if self.camera_disconnect_timeout_sec > 0.0:
                    return None

            elapsed = now - self._camera_disconnected_since
            if elapsed >= self.camera_disconnect_timeout_sec:
                if self._can_trigger_locked("CAMERA_DISCONNECTED", now):
                    self._last_triggered["CAMERA_DISCONNECTED"] = now
                    should_emit = True

        if not should_emit:
            return None

        timeout_int = int(self.camera_disconnect_timeout_sec)
        return self._emit_notification(
            db,
            rule_name="CAMERA_DISCONNECTED",
            title="Kamera Bağlantısı Koptu",
            message=(
                f"Kamera akışı {timeout_int} saniyedir yanıt vermiyor. "
                "Video kaynağını veya ağ bağlantısını kontrol edin."
            ),
        )

    def evaluate_barrier_blocked(
        self,
        db: Session,
        *,
        free_count: int,
        ultrasonic_cm: float | None,
        gate_trigger: bool = False,
    ) -> Notification | None:
        """Trigger BARRIER_BLOCKED_FULL when vehicle approaches a full parking lot."""
        sensor_triggered = (
            ultrasonic_cm is not None and ultrasonic_cm < self.ultrasonic_threshold_cm
        ) or bool(gate_trigger)
        if free_count > 0 or not sensor_triggered:
            return None

        now = self._time_fn()
        with self._lock:
            if not self._can_trigger_locked("BARRIER_BLOCKED_FULL", now):
                return None
            self._last_triggered["BARRIER_BLOCKED_FULL"] = now

        dist_info = (
            f" ({ultrasonic_cm:.1f} cm)" if ultrasonic_cm is not None else ""
        )
        return self._emit_notification(
            db,
            rule_name="BARRIER_BLOCKED_FULL",
            title="Dolu Otoparka Giriş Denemesi",
            message=(
                f"Kapasite dolu (0 boş yer) iken giriş sensöründe araç algılandı{dist_info}. "
                "Güvenlik kilidi nedeniyle bariyer kapalı tutuldu."
            ),
        )

    def evaluate_tick(
        self,
        db: Session,
        *,
        free_count: int,
        total_capacity: int,
        camera_connected: bool,
        ultrasonic_cm: float | None,
        gate_trigger: bool = False,
    ) -> list[Notification]:
        """Evaluate all periodic rules and return newly created notifications."""
        created: list[Notification] = []
        created.extend(self.evaluate_capacity(db, free_count, total_capacity))

        cam_notif = self.evaluate_camera_health(db, camera_connected)
        if cam_notif is not None:
            created.append(cam_notif)

        barrier_notif = self.evaluate_barrier_blocked(
            db,
            free_count=free_count,
            ultrasonic_cm=ultrasonic_cm,
            gate_trigger=gate_trigger,
        )
        if barrier_notif is not None:
            created.append(barrier_notif)

        return created
