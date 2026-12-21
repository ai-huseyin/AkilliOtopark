"""Camera streaming package (SSRF validation, providers, stream manager)."""

from app.services.camera.providers import (
    BaseCameraProvider,
    DemoCameraProvider,
    IPWebcamProvider,
    USBCameraProvider,
)
from app.services.camera.stream_manager import StreamManager, build_camera_provider
from app.services.camera.validator import (
    CameraValidationError,
    validate_camera_source,
    validate_camera_url,
    validate_usb_device_index,
)

__all__ = [
    "BaseCameraProvider",
    "CameraValidationError",
    "DemoCameraProvider",
    "IPWebcamProvider",
    "StreamManager",
    "USBCameraProvider",
    "build_camera_provider",
    "validate_camera_source",
    "validate_camera_url",
    "validate_usb_device_index",
]
