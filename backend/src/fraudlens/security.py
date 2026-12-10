"""Centralized HTTP security primitives, input bounds, and ASGI header/rate-limit middleware."""
from __future__ import annotations

import ipaddress
import json
import math
import os
import re
import threading
import time
from collections import OrderedDict, deque
from typing import Any

from fastapi import Request

_BRACKETED_IPV6_RE = re.compile(r'^\[([0-9a-fA-F:]+)\](?::([1-9][0-9]{0,4}))?$')
_HOST_PORT_RE = re.compile(r'^([A-Za-z0-9.-]+)(?::([1-9][0-9]{0,4}))?$')
_MUTATION_METHODS = frozenset({'POST', 'PUT', 'PATCH', 'DELETE'})
_BINARY_UPLOAD_PREFIXES = (
    b'\x7fELF',
    b'MZ',
    b'%PDF-',
    b'PK\x03\x04',
    b'PK\x05\x06',
    b'\x89PNG\r\n\x1a\n',
    b'\xff\xd8\xff',
    b'GIF87a',
    b'GIF89a',
    b'#!/',
)
_COMMON_SECURITY_HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (b'x-content-type-options', b'nosniff'),
    (b'x-frame-options', b'DENY'),
    (b'referrer-policy', b'no-referrer'),
    (b'permissions-policy', b'camera=(), microphone=(), geolocation=(), payment=(), usb=()'),
    (b'cross-origin-opener-policy', b'same-origin'),
    (b'cross-origin-resource-policy', b'same-origin'),
    (b'x-permitted-cross-domain-policies', b'none'),
)
_API_CSP = b"default-src 'none'; frame-ancestors 'none'"
_HTML_CSP = (
    b"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    b"connect-src 'self' http://127.0.0.1:8000; object-src 'none'; base-uri 'none'; "
    b"form-action 'none'; frame-ancestors 'none'"
)


class PayloadTooLargeError(ValueError):
    """Request body exceeded the configured byte cap."""


class InvalidMediaTypeError(ValueError):
    """Request Content-Type did not match the expected media type."""


def validate_local_host(request: Request) -> bool:
    """Strictly validate a single Host header against loopback or TestClient scope."""
    hosts = request.headers.getlist('host')
    if len(hosts) != 1:
        return False
    raw = hosts[0]
    if not raw or len(raw) > 255:
        return False
    if any(ord(ch) < 32 or ord(ch) == 127 or ch.isspace() or ch in '@/\\?#' for ch in raw):
        return False

    ipv6_match = _BRACKETED_IPV6_RE.fullmatch(raw)
    if ipv6_match:
        host_part, port_part = ipv6_match.group(1), ipv6_match.group(2)
        if port_part is not None and not 1 <= int(port_part) <= 65535:
            return False
        try:
            return ipaddress.ip_address(host_part).is_loopback
        except ValueError:
            return False

    host_match = _HOST_PORT_RE.fullmatch(raw)
    if not host_match:
        return False
    host_part, port_part = host_match.group(1), host_match.group(2)
    if port_part is not None and not 1 <= int(port_part) <= 65535:
        return False
    lowered = host_part.lower()
    if lowered == 'localhost':
        return True
    if lowered == 'testserver':
        return request.client is not None and request.client.host == 'testclient'
    try:
        return ipaddress.ip_address(host_part).is_loopback
    except ValueError:
        return False


def validate_mutation_origin(request: Request) -> bool:
    """Enforce same-origin / Sec-Fetch-Site checks for browser-initiated mutations."""
    sec_fetch_site = request.headers.get('sec-fetch-site', '').strip().lower()
    if sec_fetch_site == 'cross-site':
        return False
    origins = request.headers.getlist('origin')
    if not origins:
        return True
    if len(origins) != 1:
        return False
    origin = origins[0]
    if origin.strip().lower() == 'null':
        return False
    expected = f'{request.url.scheme.lower()}://{request.headers.get("host", "")}'
    return origin == expected


def require_json_content_type(request: Request) -> None:
    """Require application/json Content-Type before reading a JSON body."""
    media_type = request.headers.get('content-type', '').split(';', 1)[0].strip().lower()
    if media_type != 'application/json':
        raise InvalidMediaTypeError('Content-Type must be application/json')


async def read_bounded_json(request: Request, max_bytes: int) -> Any:
    """Stream and parse a JSON body without buffering beyond max_bytes."""
    lengths = request.headers.getlist('content-length')
    if len(lengths) > 1:
        raise ValueError('Duplicate Content-Length header')
    if len(lengths) == 1:
        length_text = lengths[0].strip()
        if not length_text.isascii() or not length_text.isdecimal():
            raise ValueError('Invalid Content-Length header')
        if int(length_text) > max_bytes:
            raise PayloadTooLargeError('Request body exceeds maximum size')

    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > max_bytes:
            raise PayloadTooLargeError('Request body exceeds maximum size')
        body.extend(chunk)
    return json.loads(bytes(body))


def is_disallowed_binary_upload(data: bytes) -> bool:
    """Reject NUL bytes and common binary/executable/archive signatures in CSV uploads."""
    if b'\x00' in data:
        return True
    return data.startswith(_BINARY_UPLOAD_PREFIXES)


def _env_limit(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None:
        return default
    text = raw.strip()
    if not text.isascii() or not text.isdecimal():
        return default
    parsed = int(text)
    if not 1 <= parsed <= 10000:
        return default
    return parsed


class SlidingWindowRateLimiter:
    """Thread-safe bounded sliding-window rate limiter keyed by (client_ip, bucket)."""

    def __init__(
        self,
        *,
        mutation_limit: int = 60,
        read_limit: int = 300,
        window_seconds: float = 60.0,
        max_keys: int = 4096,
    ) -> None:
        self.mutation_limit = mutation_limit
        self.read_limit = read_limit
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._lock = threading.Lock()
        self._buckets: OrderedDict[tuple[str, str], deque[float]] = OrderedDict()

    @classmethod
    def from_env(cls) -> SlidingWindowRateLimiter:
        return cls(
            mutation_limit=_env_limit('FRAUDLENS_RATE_LIMIT_MUTATIONS', 60),
            read_limit=_env_limit('FRAUDLENS_RATE_LIMIT_READS', 300),
        )

    def check(self, client_ip: str, method: str) -> tuple[bool, int]:
        bucket = 'mutation' if method.upper() in _MUTATION_METHODS else 'read'
        limit = self.mutation_limit if bucket == 'mutation' else self.read_limit
        key = (client_ip or 'unknown', bucket)
        now = time.monotonic()
        cutoff = now - self.window_seconds

        with self._lock:
            timestamps = self._buckets.get(key)
            if timestamps is None:
                if len(self._buckets) >= self.max_keys:
                    self._buckets.popitem(last=False)
                timestamps = deque()
                self._buckets[key] = timestamps
            else:
                self._buckets.move_to_end(key)

            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()

            if len(timestamps) >= limit:
                retry_after = max(1, math.ceil(self.window_seconds - (now - timestamps[0])))
                return False, retry_after

            timestamps.append(now)
            return True, 0


def _rate_limit_payload(path: str) -> dict[str, Any]:
    if path.startswith(('/api/csv-pipeline/', '/api/coverage/')):
        return {
            'error': {
                'code': 'rate_limited',
                'message': 'Too many requests. Try again shortly.',
                'retryable': True,
            }
        }
    if path.startswith(('/api/investigation/', '/api/knowledge/')):
        return {
            'contract_version': 1,
            'error': {
                'code': 'store_busy',
                'message': 'Too many requests. Try again shortly.',
                'retryable': True,
            },
        }
    return {
        'error': {
            'code': 'invalid_request',
            'message': 'Too many requests. Try again shortly.',
        }
    }


def _apply_security_headers(
    raw_headers: list[tuple[bytes, bytes]],
    *,
    path: str,
    scheme: str,
) -> list[tuple[bytes, bytes]]:
    headers = list(raw_headers)
    present = {name.lower() for name, _ in headers}
    content_type = b''
    for name, value in headers:
        if name.lower() == b'content-type':
            content_type = value.split(b';', 1)[0].strip().lower()
            break

    for name, value in _COMMON_SECURITY_HEADERS:
        if name not in present:
            headers.append((name, value))
            present.add(name)

    if path == '/api' or path.startswith('/api/'):
        if b'cache-control' not in present:
            headers.append((b'cache-control', b'no-store'))
            present.add(b'cache-control')
        if b'content-security-policy' not in present:
            headers.append((b'content-security-policy', _API_CSP))
            present.add(b'content-security-policy')
    elif content_type == b'text/html':
        if b'content-security-policy' not in present:
            headers.append((b'content-security-policy', _HTML_CSP))
            present.add(b'content-security-policy')

    if scheme == 'https' and b'strict-transport-security' not in present:
        headers.append((b'strict-transport-security', b'max-age=31536000; includeSubDomains'))

    return headers


class SecurityMiddleware:
    """Pure ASGI middleware for API rate limiting and defensive response headers."""

    def __init__(self, app: Any, rate_limiter: SlidingWindowRateLimiter | None = None) -> None:
        self.app = app
        self.rate_limiter = rate_limiter or SlidingWindowRateLimiter.from_env()

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get('type') != 'http':
            await self.app(scope, receive, send)
            return

        path = scope.get('path', '')
        method = scope.get('method', 'GET').upper()
        scheme = str(scope.get('scheme', 'http')).lower()

        if (path == '/api' or path.startswith('/api/')) and path != '/api/health':
            client = scope.get('client')
            client_ip = client[0] if isinstance(client, (tuple, list)) and client else 'unknown'
            allowed, retry_after = self.rate_limiter.check(str(client_ip), method)
            if not allowed:
                body = json.dumps(_rate_limit_payload(path), separators=(',', ':')).encode('utf-8')
                raw_headers = [
                    (b'content-type', b'application/json'),
                    (b'retry-after', str(retry_after).encode('ascii')),
                    (b'content-length', str(len(body)).encode('ascii')),
                ]
                headers = _apply_security_headers(raw_headers, path=path, scheme=scheme)
                await send({
                    'type': 'http.response.start',
                    'status': 429,
                    'headers': headers,
                })
                await send({'type': 'http.response.body', 'body': body})
                return

        async def send_with_headers(message: dict[str, Any]) -> None:
            if message.get('type') == 'http.response.start':
                message = {
                    **message,
                    'headers': _apply_security_headers(
                        message.get('headers', []),
                        path=path,
                        scheme=scheme,
                    ),
                }
            await send(message)

        await self.app(scope, receive, send_with_headers)
