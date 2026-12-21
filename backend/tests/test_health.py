"""Tests for health endpoint, config validation, and log masking."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.core.logging import mask_sensitive_text
from app.main import app


def test_health_endpoint_returns_200_and_security_headers() -> None:
    """GET /api/health returns 200 OK with expected payload and security headers."""
    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["app"] == "AI-PARK"
    assert data["total_capacity"] == 4
    assert "timestamp" in data

    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "Content-Security-Policy" in response.headers


def test_production_rejects_weak_secret_key() -> None:
    """Production environment must reject short or default SECRET_KEY values."""
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            secret_key="dev-only-short-key",
            api_token="valid-token-value-1234",
        )


def test_cors_wildcard_is_rejected() -> None:
    """Wildcard '*' in CORS_ORIGINS must be rejected."""
    with pytest.raises(ValidationError):
        Settings(cors_origins="*")


def test_log_masking_redacts_secrets() -> None:
    """Sensitive tokens and passwords are masked before logging."""
    raw = "Auth header: Bearer my-secret-jwt-token and password=supersecret"
    masked = mask_sensitive_text(raw)
    assert "my-secret-jwt-token" not in masked
    assert "supersecret" not in masked
    assert "***REDACTED***" in masked
