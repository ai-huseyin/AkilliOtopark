"""Structured JSON logging with sensitive data masking."""

import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import re
from datetime import datetime, timezone
from typing import Any

_SENSITIVE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"((?:https?|rtsp)://)([^:@/\s]+):([^@/\s]+)@", re.IGNORECASE),
        r"\1***:***@",
    ),
    (
        re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
        r"\1***REDACTED***",
    ),
    (
        re.compile(
            r"((?:token|secret|password|api_key|apikey|secret_key|api_token)"
            r"\s*[=:]\s*['\"]?)([^'\"\s,;]+)",
            re.IGNORECASE,
        ),
        r"\1***REDACTED***",
    ),
)

_SENSITIVE_EXTRA_KEYS = frozenset(
    {"token", "secret", "password", "api_key", "secret_key", "api_token", "authorization"}
)


def mask_sensitive_text(text: str) -> str:
    """Mask tokens, passwords, and secrets in log text."""
    masked = text
    for pattern, replacement in _SENSITIVE_PATTERNS:
        masked = pattern.sub(replacement, masked)
    return masked


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON with secret masking."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": mask_sensitive_text(record.getMessage()),
        }

        if record.exc_info:
            payload["exception"] = mask_sensitive_text(
                self.formatException(record.exc_info)
            )

        for key, value in record.__dict__.items():
            if key.startswith("_") or key in {
                "name",
                "msg",
                "args",
                "levelname",
                "levelno",
                "pathname",
                "filename",
                "module",
                "exc_info",
                "exc_text",
                "stack_info",
                "lineno",
                "funcName",
                "created",
                "msecs",
                "relativeCreated",
                "thread",
                "threadName",
                "processName",
                "process",
                "message",
                "taskName",
            }:
                continue
            if key.lower() in _SENSITIVE_EXTRA_KEYS:
                payload[key] = "***REDACTED***"
            elif isinstance(value, str):
                payload[key] = mask_sensitive_text(value)
            else:
                payload[key] = value

        return json.dumps(payload, ensure_ascii=False, default=str)


def setup_logging(
    level: str = "INFO",
    *,
    log_file: Path | str | None = None,
    max_bytes: int = 5 * 1024 * 1024,
    backup_count: int = 3,
) -> logging.Logger:
    """Configure root and application loggers with JSON output and log rotation."""
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    # Avoid duplicate handlers when reloaded
    root_logger.handlers.clear()

    formatter = JsonFormatter()
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    root_logger.addHandler(stream_handler)

    target_log = (
        Path(log_file)
        if log_file is not None
        else Path(__file__).resolve().parents[3] / "data" / "logs" / "aipark.log"
    )
    try:
        target_log.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            target_log,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)
    except OSError:
        # Keep stream logging active even if filesystem is read-only
        pass

    return logging.getLogger("aipark")
