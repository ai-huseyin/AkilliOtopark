"""Computer vision services for ROI management, occupancy detection, and SCADA overlay."""

from app.services.vision.detector import (
    COLOR_FREE_BGR,
    COLOR_OCCUPIED_BGR,
    FrameAnalysisResult,
    OccupancyChangeEvent,
    ParkingDetector,
    SpotDetectionResult,
    TemporalDebounceFilter,
    draw_scada_overlay,
    persist_occupancy_events,
)
from app.services.vision.roi_manager import (
    DEFAULT_ROI_POLYGONS,
    ROIManager,
    validate_normalized_polygon,
    validate_spot_code,
)

__all__ = [
    "COLOR_FREE_BGR",
    "COLOR_OCCUPIED_BGR",
    "DEFAULT_ROI_POLYGONS",
    "FrameAnalysisResult",
    "OccupancyChangeEvent",
    "ParkingDetector",
    "ROIManager",
    "SpotDetectionResult",
    "TemporalDebounceFilter",
    "draw_scada_overlay",
    "persist_occupancy_events",
    "validate_normalized_polygon",
    "validate_spot_code",
]
