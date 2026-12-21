"""Security middleware, Bearer/API token verification, and WebSocket auth."""

from __future__ import annotations

import secrets
from typing import Callable

from fastapi import Depends, Header, HTTPException, Request, Response, WebSocket, status
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import Settings, get_settings

SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data: blob:; "
        "style-src 'self' 'unsafe-inline'; script-src 'self'"
    ),
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def apply_security_headers(response: Response) -> Response:
    """Attach mandatory HTTP security headers to a response."""
    for header_name, header_value in SECURITY_HEADERS.items():
        response.headers[header_name] = header_value
    return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Middleware ensuring every HTTP response carries mandatory security headers."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        response = await call_next(request)
        return apply_security_headers(response)


def extract_bearer_token(authorization: str | None) -> str | None:
    """Extract token from an 'Authorization: Bearer <token>' header."""
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


def verify_api_token(
    provided_token: str | None,
    settings: Settings | None = None,
) -> bool:
    """Verify an API token using constant-time comparison."""
    cfg = settings or get_settings()
    expected = (cfg.api_token or "").strip()
    if not expected or not provided_token:
        return False
    return secrets.compare_digest(provided_token.strip(), expected)


async def require_api_token(
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    settings: Settings = Depends(get_settings),
) -> str:
    """FastAPI dependency enforcing Bearer or X-API-Key authentication."""
    token = extract_bearer_token(authorization) or (
        x_api_key.strip() if x_api_key else None
    )
    if not verify_api_token(token, settings):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    assert token is not None
    return token


def verify_websocket_token(
    websocket: WebSocket,
    query_token: str | None = None,
    settings: Settings | None = None,
) -> bool:
    """Validate token from WebSocket query string or request headers."""
    auth_header = websocket.headers.get("authorization")
    api_key_header = websocket.headers.get("x-api-key")
    candidate = (
        (query_token.strip() if query_token else None)
        or extract_bearer_token(auth_header)
        or (api_key_header.strip() if api_key_header else None)
    )
    return verify_api_token(candidate, settings)
