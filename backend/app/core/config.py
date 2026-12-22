"""Centralized type-safe configuration using Pydantic Settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve repository root .env regardless of working directory (root or backend/)
_ROOT_DIR = Path(__file__).resolve().parents[3]
_DEFAULT_ENV_FILE = _ROOT_DIR / ".env"

PARKING_SLOTS: tuple[str, ...] = ("P1", "P2", "P3", "P4")

ARDUINO_PINS: dict[str, str] = {
    "HCSR04_TRIG": "D6",
    "HCSR04_ECHO": "D7",
    "SERVO_BARRIER": "D9",
    "LED_GREEN": "D4",
    "LED_RED": "D5",
    "BUZZER": "D3",
    "LCD_SDA": "A4",
    "LCD_SCL": "A5",
}

_WEAK_SECRET_MARKERS = (
    "changeme",
    "change-this",
    "dev-only",
    "default",
    "secret",
    "example",
    "123456",
)


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=str(_DEFAULT_ENV_FILE) if _DEFAULT_ENV_FILE.exists() else ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_env: Literal["development", "staging", "production"] = "development"
    app_name: str = "AI-PARK"
    app_host: str = "127.0.0.1"
    app_port: int = Field(default=8000, ge=1, le=65535)
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # Security & Concurrency Limits
    secret_key: str = ""
    api_token: str = ""
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    max_mjpeg_connections: int = Field(default=5, ge=1, le=50)
    max_ws_connections: int = Field(default=20, ge=1, le=200)

    # Database
    database_url: str = "sqlite:///./data/aipark.db"

    # Camera
    camera_source_type: Literal["ip_webcam", "rtsp", "usb", "demo"] = "demo"
    camera_source_url: str = ""
    camera_analysis_fps: int = Field(default=12, ge=1, le=30)
    camera_stream_fps: int = Field(default=15, ge=1, le=30)

    # Arduino
    arduino_port: str = "COM3"
    arduino_baudrate: int = Field(default=9600, ge=1200, le=115200)

    # System
    demo_mode: bool = True
    total_capacity: int = Field(default=4, ge=1, le=4)

    @property
    def cors_origins_list(self) -> list[str]:
        """Return parsed list of allowed CORS origins."""
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        """Disallow wildcard '*' CORS origin to prevent insecure credential sharing."""
        origins = [item.strip() for item in value.split(",") if item.strip()]
        if "*" in origins:
            raise ValueError("Wildcard '*' is not allowed in CORS_ORIGINS.")
        return value

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        """Enforce strong SECRET_KEY and API_TOKEN in production environment."""
        if self.app_env == "production":
            key_lower = self.secret_key.lower()
            if len(self.secret_key) < 32 or any(
                marker in key_lower for marker in _WEAK_SECRET_MARKERS
            ):
                raise ValueError(
                    "Production environment requires a strong SECRET_KEY (>= 32 chars)."
                )
            if len(self.api_token) < 16:
                raise ValueError(
                    "Production environment requires a valid API_TOKEN (>= 16 chars)."
                )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
