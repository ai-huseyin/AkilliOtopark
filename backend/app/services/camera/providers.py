"""Abstract and concrete camera stream providers (IP/RTSP, USB, Demo)."""

from abc import ABC, abstractmethod
from datetime import datetime, timezone
import logging
import math
from pathlib import Path
import time
from typing import Any
from urllib.parse import urlparse, urlunparse

import cv2
import numpy as np

from app.services.camera.validator import (
    CameraValidationError,
    validate_camera_url,
    validate_http_redirects,
    validate_usb_device_index,
)

logger = logging.getLogger("aipark.camera")


def _mask_url_credentials(url: str) -> str:
    """Redact username/password from a URL before logging or exposing status."""
    parsed = urlparse(url)
    if parsed.username is None and parsed.password is None:
        return url
    host = parsed.hostname or ""
    port_part = f":{parsed.port}" if parsed.port else ""
    netloc = f"***:***@{host}{port_part}"
    return urlunparse(parsed._replace(netloc=netloc))


class BaseCameraProvider(ABC):
    """Abstract interface for all camera sources."""

    source_type: str = "base"

    @abstractmethod
    def connect(self) -> bool:
        """Open connection to the camera source."""

    @abstractmethod
    def read_frame(self) -> np.ndarray | None:
        """Read a single BGR frame, or None if unavailable."""

    @abstractmethod
    def release(self) -> None:
        """Release underlying capture resources."""

    @abstractmethod
    def get_status(self) -> dict[str, Any]:
        """Return safe diagnostic status dictionary."""


class IPWebcamProvider(BaseCameraProvider):
    """HTTP/MJPEG or RTSP camera provider with timeout and exponential backoff."""

    def __init__(
        self,
        url: str,
        *,
        source_type: str = "ip_webcam",
        open_timeout_ms: int = 5000,
        read_timeout_ms: int = 5000,
        max_frame_bytes: int = 10 * 1024 * 1024,
        max_frame_pixels: int = 4096 * 4096,
        base_backoff_sec: float = 0.5,
        max_backoff_sec: float = 15.0,
        backoff_factor: float = 2.0,
    ) -> None:
        allowed = (
            frozenset({"rtsp"})
            if source_type == "rtsp"
            else frozenset({"http", "https", "rtsp"})
        )
        self.url = validate_camera_url(url, allowed_schemes=allowed)
        self.masked_url = _mask_url_credentials(self.url)
        self.source_type = source_type
        self.open_timeout_ms = open_timeout_ms
        self.read_timeout_ms = read_timeout_ms
        self.max_frame_bytes = max_frame_bytes
        self.max_frame_pixels = max_frame_pixels
        self.base_backoff_sec = base_backoff_sec
        self.max_backoff_sec = max_backoff_sec
        self.backoff_factor = backoff_factor

        self._cap: cv2.VideoCapture | None = None
        self._connected = False
        self._reconnect_attempts = 0
        self._next_retry_at = 0.0
        self._last_error: str | None = None

    def _schedule_backoff(self) -> None:
        self._reconnect_attempts += 1
        delay = min(
            self.max_backoff_sec,
            self.base_backoff_sec * (self.backoff_factor ** (self._reconnect_attempts - 1)),
        )
        self._next_retry_at = time.monotonic() + delay

    def connect(self) -> bool:
        """Connect to the IP/RTSP stream via OpenCV VideoCapture."""
        self.release()
        try:
            target_url = self.url
            if self.source_type == "ip_webcam" and target_url.lower().startswith(
                ("http://", "https://")
            ):
                target_url = validate_http_redirects(target_url)

            cap = cv2.VideoCapture(target_url)
            if hasattr(cv2, "CAP_PROP_OPEN_TIMEOUT_MSEC"):
                cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, float(self.open_timeout_ms))
            if hasattr(cv2, "CAP_PROP_READ_TIMEOUT_MSEC"):
                cap.set(cv2.CAP_PROP_READ_TIMEOUT_MSEC, float(self.read_timeout_ms))

            if not cap.isOpened():
                cap.release()
                self._connected = False
                self._last_error = f"Failed to open stream: {self.masked_url}"
                self._schedule_backoff()
                logger.warning(
                    "IP camera connect failed",
                    extra={
                        "source_type": self.source_type,
                        "url": self.masked_url,
                        "attempt": self._reconnect_attempts,
                    },
                )
                return False

            self._cap = cap
            self._connected = True
            self._reconnect_attempts = 0
            self._next_retry_at = 0.0
            self._last_error = None
            logger.info(
                "IP camera connected",
                extra={"source_type": self.source_type, "url": self.masked_url},
            )
            return True
        except CameraValidationError as exc:
            self._connected = False
            self._last_error = str(exc)
            self._schedule_backoff()
            logger.warning(
                "IP camera blocked by SSRF/redirect check",
                extra={"source_type": self.source_type, "url": self.masked_url},
            )
            return False
        except Exception as exc:
            self._connected = False
            self._last_error = str(exc)
            self._schedule_backoff()
            logger.warning(
                "IP camera connect error",
                extra={"source_type": self.source_type, "url": self.masked_url},
                exc_info=exc,
            )
            return False

    def read_frame(self) -> np.ndarray | None:
        """Read next frame, attempting backoff-gated reconnection on failure."""
        if not self._connected or self._cap is None:
            if time.monotonic() < self._next_retry_at:
                return None
            if not self.connect():
                return None

        assert self._cap is not None
        ok, frame = self._cap.read()
        if not ok or frame is None:
            self._connected = False
            self._last_error = "Stream read failed or ended"
            self.release()
            self._schedule_backoff()
            return None

        frame_pixels = int(frame.shape[0]) * int(frame.shape[1])
        if frame.nbytes > self.max_frame_bytes or frame_pixels > self.max_frame_pixels:
            self._connected = False
            self._last_error = "Camera frame exceeded maximum allowed size"
            self.release()
            self._schedule_backoff()
            logger.warning(
                "Dropped oversized camera frame",
                extra={
                    "source_type": self.source_type,
                    "url": self.masked_url,
                    "frame_bytes": int(frame.nbytes),
                    "frame_pixels": frame_pixels,
                },
            )
            return None

        self._reconnect_attempts = 0
        self._last_error = None
        return frame

    def release(self) -> None:
        """Release OpenCV capture handle."""
        if self._cap is not None:
            try:
                self._cap.release()
            finally:
                self._cap = None
        self._connected = False

    def get_status(self) -> dict[str, Any]:
        """Return safe status metadata without leaking credentials."""
        return {
            "source_type": self.source_type,
            "target": self.masked_url,
            "connected": self._connected,
            "reconnect_attempts": self._reconnect_attempts,
            "last_error": self._last_error,
        }


class USBCameraProvider(BaseCameraProvider):
    """Virtual/USB camera provider (e.g., DroidCam, Iriun, or local webcam)."""

    source_type = "usb"

    def __init__(self, device_index: int | str = 0) -> None:
        self.device_index = validate_usb_device_index(device_index)
        self._cap: cv2.VideoCapture | None = None
        self._connected = False
        self._last_error: str | None = None

    def connect(self) -> bool:
        """Open local USB/virtual camera device."""
        self.release()
        try:
            cap = cv2.VideoCapture(self.device_index)
            if not cap.isOpened():
                cap.release()
                self._connected = False
                self._last_error = f"USB camera index {self.device_index} unavailable"
                logger.warning(
                    "USB camera connect failed",
                    extra={"device_index": self.device_index},
                )
                return False

            self._cap = cap
            self._connected = True
            self._last_error = None
            logger.info(
                "USB camera connected",
                extra={"device_index": self.device_index},
            )
            return True
        except CameraValidationError as exc:
            self._connected = False
            self._last_error = str(exc)
            self._schedule_backoff()
            logger.warning(
                "IP camera blocked by SSRF/redirect check",
                extra={"source_type": self.source_type, "url": self.masked_url},
            )
            return False
        except Exception as exc:
            self._connected = False
            self._last_error = str(exc)
            return False

    def read_frame(self) -> np.ndarray | None:
        """Read next frame from USB device."""
        if not self._connected or self._cap is None:
            return None
        ok, frame = self._cap.read()
        if not ok or frame is None:
            self._connected = False
            self._last_error = f"Failed to read frame from USB index {self.device_index}"
            return None
        return frame

    def release(self) -> None:
        """Release USB VideoCapture handle."""
        if self._cap is not None:
            try:
                self._cap.release()
            finally:
                self._cap = None
        self._connected = False

    def get_status(self) -> dict[str, Any]:
        """Return USB provider status."""
        return {
            "source_type": self.source_type,
            "target": self.device_index,
            "connected": self._connected,
            "last_error": self._last_error,
        }


class DemoCameraProvider(BaseCameraProvider):
    """Demo camera provider using a looping video file or synthetic OpenCV scene."""

    source_type = "demo"

    def __init__(
        self,
        video_path: str | None = None,
        *,
        width: int = 640,
        height: int = 360,
    ) -> None:
        self.width = width
        self.height = height
        self.video_path = video_path
        self._cap: cv2.VideoCapture | None = None
        self._use_video_file = False
        self._connected = False
        self._frame_index = 0
        self._start_time = time.monotonic()

    def connect(self) -> bool:
        """Open sample video if available, otherwise activate synthetic generator."""
        self.release()
        self._start_time = time.monotonic()
        self._frame_index = 0

        if self.video_path:
            candidate = Path(self.video_path)
            if candidate.is_file():
                cap = cv2.VideoCapture(str(candidate))
                if cap.isOpened():
                    self._cap = cap
                    self._use_video_file = True
                    self._connected = True
                    logger.info(
                        "Demo camera using video file",
                        extra={"video_path": str(candidate)},
                    )
                    return True
                cap.release()

        self._use_video_file = False
        self._connected = True
        logger.info("Demo camera using synthetic parking scene")
        return True

    def read_frame(self) -> np.ndarray | None:
        """Read next looping video frame or render a synthetic parking lot frame."""
        if not self._connected:
            self.connect()

        if self._use_video_file and self._cap is not None:
            ok, frame = self._cap.read()
            if not ok or frame is None:
                self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = self._cap.read()
            if ok and frame is not None:
                self._frame_index += 1
                return frame
            # Fallback to synthetic if video file becomes unreadable
            self._use_video_file = False
            self._cap.release()
            self._cap = None

        self._frame_index += 1
        return self._render_synthetic_frame()

    def _draw_car(
        self,
        frame: np.ndarray,
        x: int,
        y: int,
        w: int,
        h: int,
        body_color: tuple[int, int, int],
    ) -> None:
        """Draw a top-down stylized vehicle inside a bounding box."""
        # Drop shadow
        cv2.rectangle(frame, (x + 4, y + 4), (x + w + 4, y + h + 4), (24, 26, 30), -1)
        # Car body
        cv2.rectangle(frame, (x, y), (x + w, y + h), body_color, -1)
        cv2.rectangle(frame, (x, y), (x + w, y + h), (220, 225, 230), 1)
        # Cabin / windshield
        cabin_margin_x = max(8, w // 6)
        cabin_margin_y = max(10, h // 5)
        cv2.rectangle(
            frame,
            (x + cabin_margin_x, y + cabin_margin_y),
            (x + w - cabin_margin_x, y + h - cabin_margin_y),
            (45, 55, 68),
            -1,
        )
        # Headlights
        cv2.rectangle(frame, (x + 6, y + 2), (x + 18, y + 6), (180, 245, 255), -1)
        cv2.rectangle(frame, (x + w - 18, y + 2), (x + w - 6, y + 6), (180, 245, 255), -1)

    def _render_synthetic_frame(self) -> np.ndarray:
        """Render a synthetic 4-slot parking lot (P1..P4) with animated vehicles."""
        frame = np.full((self.height, self.width, 3), (42, 46, 52), dtype=np.uint8)

        # Driving lane at bottom
        lane_y = int(self.height * 0.68)
        cv2.rectangle(frame, (0, lane_y), (self.width, self.height), (54, 58, 66), -1)
        for dash_x in range(20, self.width, 60):
            cv2.rectangle(
                frame,
                (dash_x, lane_y + (self.height - lane_y) // 2 - 2),
                (dash_x + 30, lane_y + (self.height - lane_y) // 2 + 2),
                (175, 180, 188),
                -1,
            )

        # 4 parking slots P1..P4
        slot_margin_x = 28
        slot_gap = 18
        slot_w = (self.width - 2 * slot_margin_x - 3 * slot_gap) // 4
        slot_y1 = 44
        slot_y2 = lane_y - 16

        elapsed = time.monotonic() - self._start_time
        # Initial state (t < 3s): P1, P3, P4 occupied, P2 free (deterministic for tests/startup).
        # Afterwards, cycle P1..P4 sequentially every 24s so all 4 spots demonstrate
        # arrivals, full capacity (4/4), and departures during Demo Mode presentations.
        phase = elapsed % 24.0
        if phase < 3.0:
            occupied_map = {"P1": True, "P2": False, "P3": True, "P4": True}
        elif phase < 6.0:
            occupied_map = {"P1": True, "P2": True, "P3": True, "P4": True}
        elif phase < 9.0:
            occupied_map = {"P1": False, "P2": True, "P3": True, "P4": True}
        elif phase < 12.0:
            occupied_map = {"P1": False, "P2": True, "P3": False, "P4": True}
        elif phase < 15.0:
            occupied_map = {"P1": True, "P2": True, "P3": False, "P4": False}
        elif phase < 18.0:
            occupied_map = {"P1": True, "P2": False, "P3": False, "P4": False}
        elif phase < 21.0:
            occupied_map = {"P1": True, "P2": False, "P3": True, "P4": False}
        else:
            occupied_map = {"P1": True, "P2": False, "P3": True, "P4": True}

        car_colors = {
            "P1": (180, 110, 50),
            "P2": (70, 155, 195),
            "P3": (60, 145, 215),
            "P4": (95, 165, 95),
        }

        for idx, label in enumerate(("P1", "P2", "P3", "P4")):
            sx1 = slot_margin_x + idx * (slot_w + slot_gap)
            sx2 = sx1 + slot_w
            is_occ = occupied_map[label]
            border_color = (70, 90, 220) if is_occ else (80, 195, 110)

            cv2.rectangle(frame, (sx1, slot_y1), (sx2, slot_y2), (34, 38, 44), -1)
            cv2.rectangle(frame, (sx1, slot_y1), (sx2, slot_y2), border_color, 2)
            cv2.putText(
                frame,
                label,
                (sx1 + 10, slot_y1 + 24),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,
                (235, 240, 245),
                2,
                cv2.LINE_AA,
            )

            if is_occ:
                car_w = slot_w - 28
                car_h = (slot_y2 - slot_y1) - 48
                car_x = sx1 + 14
                car_y = slot_y1 + 34
                if label == "P3":
                    # Slight smooth entry/exit offset at transitions
                    offset = int(6 * math.sin(elapsed * 2.0))
                    car_y = max(slot_y1 + 30, min(slot_y2 - car_h - 6, car_y + offset))
                self._draw_car(frame, car_x, car_y, car_w, car_h, car_colors[label])

        # Moving patrol/passing car in the lower driving lane
        lane_car_w = 84
        lane_car_h = 44
        travel_span = self.width + lane_car_w * 2
        lane_car_x = int((elapsed * 95) % travel_span) - lane_car_w
        lane_car_y = lane_y + (self.height - lane_y - lane_car_h) // 2
        self._draw_car(frame, lane_car_x, lane_car_y, lane_car_w, lane_car_h, (195, 195, 205))

        # Top HUD bar
        cv2.rectangle(frame, (0, 0), (self.width, 30), (20, 24, 28), -1)
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        cv2.putText(
            frame,
            f"AI-PARK DEMO STREAM  |  {ts}",
            (12, 20),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (160, 225, 185),
            1,
            cv2.LINE_AA,
        )

        return frame

    def release(self) -> None:
        """Release video file capture if used."""
        if self._cap is not None:
            try:
                self._cap.release()
            finally:
                self._cap = None
        self._connected = False

    def get_status(self) -> dict[str, Any]:
        """Return demo camera status."""
        return {
            "source_type": self.source_type,
            "target": self.video_path if self._use_video_file else "synthetic",
            "connected": self._connected,
            "frame_index": self._frame_index,
        }
