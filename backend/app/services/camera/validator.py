"""SSRF-safe camera URL and USB device index validation."""

import ipaddress
import re
import socket
from urllib.parse import urljoin, urlparse

import httpx

ALLOWED_URL_SCHEMES: frozenset[str] = frozenset({"http", "https", "rtsp"})
MIN_USB_INDEX = 0
MAX_USB_INDEX = 4

_BLOCKED_HOSTNAMES: frozenset[str] = frozenset(
    {
        "metadata.google.internal",
        "metadata.goog",
        "instance-data",
    }
)

_HOSTNAME_LABEL_RE = re.compile(r"^[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?$")


class CameraValidationError(ValueError):
    """Raised when a camera URL, scheme, host, or USB index fails security validation."""


def _resolve_and_validate_hostname(hostname: str, port: int | None) -> None:
    """Resolve hostname via DNS and verify all returned IPs pass SSRF checks."""
    try:
        addr_infos = socket.getaddrinfo(
            hostname,
            port or 80,
            type=socket.SOCK_STREAM,
        )
    except socket.gaierror:
        # Offline / mDNS hostnames may not resolve in isolated environments
        return

    for info in addr_infos:
        sockaddr = info[4]
        if not sockaddr:
            continue
        raw_ip = str(sockaddr[0]).split("%", 1)[0]
        try:
            ip_obj = ipaddress.ip_address(raw_ip)
        except ValueError:
            continue
        _validate_ip_address(ip_obj)


def validate_http_redirects(
    url: str,
    *,
    max_redirects: int = 3,
    timeout_sec: float = 3.0,
) -> str:
    """Verify HTTP(S) camera URL does not redirect to an SSRF-blocked destination."""
    current = validate_camera_url(url, allowed_schemes=frozenset({"http", "https"}))
    with httpx.Client(follow_redirects=False, timeout=timeout_sec) as client:
        for _ in range(max_redirects):
            try:
                resp = client.head(current)
            except httpx.HTTPError:
                return current
            if resp.status_code not in {301, 302, 303, 307, 308}:
                return current
            location = resp.headers.get("location")
            if not location:
                return current
            next_url = urljoin(current, location)
            current = validate_camera_url(
                next_url, allowed_schemes=frozenset({"http", "https"})
            )
    raise CameraValidationError(
        f"Exceeded maximum HTTP redirects ({max_redirects}) for camera URL."
    )


def _is_valid_hostname(hostname: str) -> bool:
    """Check if a non-IP hostname is syntactically valid."""
    if not hostname or len(hostname) > 253:
        return False
    stripped = hostname.rstrip(".")
    if not stripped:
        return False
    return all(_HOSTNAME_LABEL_RE.match(label) for label in stripped.split("."))


def _validate_ip_address(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> None:
    """Reject dangerous IP ranges (cloud metadata, unspecified, multicast)."""
    if ip_obj.is_unspecified:
        raise CameraValidationError(f"Unspecified IP address '{ip_obj}' is not allowed.")

    if ip_obj.is_multicast:
        raise CameraValidationError(f"Multicast IP address '{ip_obj}' is not allowed.")

    if isinstance(ip_obj, ipaddress.IPv4Address):
        link_local_net = ipaddress.IPv4Network("169.254.0.0/16")
        if ip_obj in link_local_net:
            raise CameraValidationError(
                f"Link-local / cloud metadata IP '{ip_obj}' is blocked (SSRF protection)."
            )
    elif isinstance(ip_obj, ipaddress.IPv6Address):
        if ip_obj.is_link_local:
            raise CameraValidationError(
                f"IPv6 link-local address '{ip_obj}' is blocked (SSRF protection)."
            )


def validate_camera_url(
    url: str,
    allowed_schemes: frozenset[str] = ALLOWED_URL_SCHEMES,
) -> str:
    """Validate an IP camera or RTSP URL against SSRF and invalid scheme rules.

    Allows:
    - Schemes: http, https, rtsp (unless restricted via ``allowed_schemes``)
    - Localhost (127.0.0.1, ::1, localhost) and private LAN IPs
      (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16)
    - Valid domain / mDNS hostnames

    Rejects:
    - file://, ftp://, gopher://, javascript:, data:, and unknown schemes
    - 169.254.0.0/16 (cloud metadata), 0.0.0.0, ::, link-local IPv6, multicast
    - Known cloud metadata hostnames
    """
    if not isinstance(url, str):
        raise CameraValidationError("Camera URL must be a string.")

    cleaned = url.strip()
    if not cleaned:
        raise CameraValidationError("Camera URL cannot be empty.")

    parsed = urlparse(cleaned)
    scheme = parsed.scheme.lower()
    if scheme not in allowed_schemes:
        raise CameraValidationError(
            f"Unsupported URL scheme '{scheme or '<empty>'}'. "
            f"Allowed schemes: {', '.join(sorted(allowed_schemes))}."
        )

    hostname = parsed.hostname
    if not hostname:
        raise CameraValidationError("Camera URL must include a valid hostname or IP.")

    hostname_lower = hostname.lower()
    if hostname_lower in _BLOCKED_HOSTNAMES:
        raise CameraValidationError(
            f"Blocked metadata hostname '{hostname}' (SSRF protection)."
        )

    # Validate port if explicitly provided
    try:
        port = parsed.port
    except ValueError as exc:
        raise CameraValidationError(f"Invalid port in camera URL: {exc}") from exc
    if port is not None and not (1 <= port <= 65535):
        raise CameraValidationError(f"Port '{port}' out of range (1..65535).")

    # Check if hostname is an IP literal
    try:
        ip_obj = ipaddress.ip_address(hostname_lower)
    except ValueError:
        if not _is_valid_hostname(hostname_lower):
            raise CameraValidationError(f"Invalid camera hostname '{hostname}'.")
        _resolve_and_validate_hostname(hostname_lower, port)
    else:
        _validate_ip_address(ip_obj)

    return cleaned


def validate_usb_device_index(index: int | str) -> int:
    """Validate a USB / virtual camera device index within [0..4]."""
    if isinstance(index, bool):
        raise CameraValidationError("USB device index cannot be a boolean.")

    if isinstance(index, str):
        stripped = index.strip()
        if not stripped:
            return MIN_USB_INDEX
        if not stripped.isdigit():
            raise CameraValidationError(
                f"Invalid USB device index '{index}'. Expected integer 0..4."
            )
        parsed = int(stripped)
    elif isinstance(index, int):
        parsed = index
    else:
        raise CameraValidationError(
            f"USB device index must be an integer or numeric string, got {type(index).__name__}."
        )

    if not (MIN_USB_INDEX <= parsed <= MAX_USB_INDEX):
        raise CameraValidationError(
            f"USB device index {parsed} out of allowed range ({MIN_USB_INDEX}..{MAX_USB_INDEX})."
        )
    return parsed


def validate_camera_source(
    source_type: str,
    source_url: str = "",
) -> tuple[str, str | int | None]:
    """Validate camera source_type and source_url together.

    Returns normalized (source_type, validated_target).
    """
    normalized_type = source_type.strip().lower()

    if normalized_type == "demo":
        cleaned = source_url.strip()
        return ("demo", cleaned or None)

    if normalized_type == "usb":
        device_idx = validate_usb_device_index(source_url if source_url else 0)
        return ("usb", device_idx)

    if normalized_type == "ip_webcam":
        validated_url = validate_camera_url(
            source_url, allowed_schemes=frozenset({"http", "https"})
        )
        return ("ip_webcam", validated_url)

    if normalized_type == "rtsp":
        validated_url = validate_camera_url(
            source_url, allowed_schemes=frozenset({"rtsp"})
        )
        return ("rtsp", validated_url)

    raise CameraValidationError(
        f"Unsupported camera source_type '{source_type}'. "
        "Allowed: demo, usb, ip_webcam, rtsp."
    )
