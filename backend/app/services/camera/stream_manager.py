"""Thread-safe background camera stream manager with runtime source switching."""

import asyncio
from collections import deque
import logging
import threading
import time
from typing import Any, AsyncIterator

import cv2
import numpy as np

from app.services.camera.providers import (
    BaseCameraProvider,
    DemoCameraProvider,
    IPWebcamProvider,
    USBCameraProvider,
)
from app.services.camera.validator import validate_camera_source

logger = logging.getLogger("aipark.camera.stream")


def build_camera_provider(source_type: str, source_url: str = "") -> BaseCameraProvider:
    """Validate source parameters and construct the matching camera provider."""
    normalized_type, target = validate_camera_source(source_type, source_url)

    if normalized_type == "demo":
        video_path = target if isinstance(target, str) else None
        return DemoCameraProvider(video_path=video_path)

    if normalized_type == "usb":
        device_index = target if isinstance(target, int) else 0
        return USBCameraProvider(device_index=device_index)

    if normalized_type in {"ip_webcam", "rtsp"}:
        if not isinstance(target, str):
            raise ValueError("IP/RTSP camera provider requires a validated URL.")
        return IPWebcamProvider(url=target, source_type=normalized_type)

    raise ValueError(f"Unsupported camera source_type: {source_type}")


class StreamManager:
    """Manages background frame capture, resizing, FPS tracking, and JPEG encoding."""

    def __init__(
        self,
        source_type: str = "demo",
        source_url: str = "",
        *,
        target_width: int = 640,
        target_height: int = 360,
        target_fps: int = 15,
        jpeg_quality: int = 80,
    ) -> None:
        if target_width <= 0 or target_height <= 0:
            raise ValueError("Target resolution dimensions must be positive.")
        if not (1 <= target_fps <= 60):
            raise ValueError("target_fps must be between 1 and 60.")
        if not (1 <= jpeg_quality <= 100):
            raise ValueError("jpeg_quality must be between 1 and 100.")

        self.target_width = target_width
        self.target_height = target_height
        self.target_fps = target_fps
        self.jpeg_quality = jpeg_quality

        self._provider_lock = threading.Lock()
        self._frame_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

        self._provider: BaseCameraProvider = build_camera_provider(source_type, source_url)
        self._latest_frame: np.ndarray | None = None
        self._latest_jpeg: bytes | None = None
        self._frame_count = 0
        self._frame_timestamps: deque[float] = deque(maxlen=30)
        self._actual_fps = 0.0

    @property
    def is_running(self) -> bool:
        """Return True when the background capture thread is active."""
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        """Start background daemon thread for non-blocking frame capture."""
        if self.is_running:
            return

        with self._provider_lock:
            self._provider.connect()

        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._capture_loop,
            name="camera-stream-worker",
            daemon=True,
        )
        self._thread.start()
        logger.info(
            "StreamManager started",
            extra={
                "source_type": self._provider.source_type,
                "resolution": f"{self.target_width}x{self.target_height}",
                "target_fps": self.target_fps,
            },
        )

    def stop(self, timeout_sec: float = 3.0) -> None:
        """Stop capture thread and release active camera provider."""
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout_sec)
        self._thread = None

        with self._provider_lock:
            self._provider.release()

        logger.info("StreamManager stopped")

    def switch_source(self, source_type: str, source_url: str = "") -> dict[str, Any]:
        """Validate and switch camera source at runtime without crashing consumers."""
        new_provider = build_camera_provider(source_type, source_url)
        new_provider.connect()

        with self._provider_lock:
            old_provider = self._provider
            self._provider = new_provider
            old_provider.release()

        with self._frame_lock:
            self._latest_frame = None
            self._latest_jpeg = None
            self._frame_timestamps.clear()
            self._actual_fps = 0.0

        status = new_provider.get_status()
        logger.info("StreamManager switched source", extra={"provider_status": status})
        return status

    def _capture_loop(self) -> None:
        """Continuously capture, resize, and encode frames at target_fps."""
        frame_interval = 1.0 / float(self.target_fps)

        while not self._stop_event.is_set():
            loop_start = time.monotonic()

            with self._provider_lock:
                frame = self._provider.read_frame()

            if frame is not None:
                if frame.shape[1] != self.target_width or frame.shape[0] != self.target_height:
                    frame = cv2.resize(
                        frame,
                        (self.target_width, self.target_height),
                        interpolation=cv2.INTER_AREA,
                    )

                ok, encoded = cv2.imencode(
                    ".jpg",
                    frame,
                    [int(cv2.IMWRITE_JPEG_QUALITY), self.jpeg_quality],
                )
                jpeg_bytes = encoded.tobytes() if ok else None

                now = time.monotonic()
                with self._frame_lock:
                    self._latest_frame = frame
                    self._latest_jpeg = jpeg_bytes
                    self._frame_count += 1
                    self._frame_timestamps.append(now)
                    if len(self._frame_timestamps) >= 2:
                        span = self._frame_timestamps[-1] - self._frame_timestamps[0]
                        if span > 0:
                            self._actual_fps = round(
                                (len(self._frame_timestamps) - 1) / span, 2
                            )

            elapsed = time.monotonic() - loop_start
            sleep_time = frame_interval - elapsed
            if sleep_time > 0:
                self._stop_event.wait(timeout=sleep_time)

    def get_latest_frame(self) -> np.ndarray | None:
        """Return a thread-safe copy of the latest BGR frame, or None."""
        with self._frame_lock:
            if self._latest_frame is None:
                return None
            return self._latest_frame.copy()

    def get_latest_jpeg(self) -> bytes | None:
        """Return the latest JPEG-encoded frame bytes, or None."""
        with self._frame_lock:
            return self._latest_jpeg

    async def generate_mjpeg_frames(self) -> AsyncIterator[bytes]:
        """Async generator yielding multipart/x-mixed-replace JPEG frames."""
        interval = 1.0 / float(self.target_fps)
        while not self._stop_event.is_set():
            jpeg = self.get_latest_jpeg()
            if jpeg is not None:
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
                )
            await asyncio.sleep(interval)

    def get_status(self) -> dict[str, Any]:
        """Return stream manager health, FPS, resolution, and provider status."""
        with self._provider_lock:
            provider_status = self._provider.get_status()
        with self._frame_lock:
            actual_fps = self._actual_fps
            frame_count = self._frame_count
            has_frame = self._latest_frame is not None

        return {
            "running": self.is_running,
            "resolution": f"{self.target_width}x{self.target_height}",
            "target_fps": self.target_fps,
            "actual_fps": actual_fps,
            "frame_count": frame_count,
            "has_frame": has_frame,
            "provider": provider_status,
        }
