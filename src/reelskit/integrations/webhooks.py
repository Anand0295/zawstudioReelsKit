from __future__ import annotations

import hashlib
import hmac
import json
import socket
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import TCPServer
from typing import Any, override

SIGNATURE_HEADER = "X-Reels-Signature"
TOLERANCE_S = 300
MAX_BODY_BYTES = 64 * 1024
ALLOWED_TYPES = frozenset({"project.created", "render.started", "render.finished", "asset.updated"})


class WebhookError(ValueError):
    """Invalid webhook payload."""

    status = 400


class SignatureError(WebhookError):
    """Missing, stale or wrong webhook signature."""

    status = 401


def sign(secret: bytes, body: bytes, timestamp: int) -> str:
    """Return the signature header: HMAC-SHA256 over ``<timestamp>.<body>``."""
    mac = hmac.new(secret, f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={mac}"


def verify(secret: bytes, body: bytes, header: str, now: int | None = None, tolerance: int = TOLERANCE_S) -> None:
    """Check the signature in constant time and reject stale timestamps to block replays."""
    parts = dict(item.split("=", 1) for item in header.split(",") if "=" in item)
    try:
        timestamp = int(parts["t"])
        received = parts["v1"]
    except KeyError, ValueError:
        raise SignatureError("missing or malformed signature header") from None
    current = int(time.time()) if now is None else now
    if abs(current - timestamp) > tolerance:
        raise SignatureError("the signature is outside the time window (possible replay)")
    expected = sign(secret, body, timestamp).split("v1=", 1)[1]
    if not hmac.compare_digest(expected.encode(), received.encode(errors="replace")):
        raise SignatureError("the signature does not match")


def parse_event(body: bytes) -> dict[str, Any]:
    try:
        event = json.loads(body)
    except ValueError, RecursionError:
        raise WebhookError("the body is not valid JSON") from None
    if not isinstance(event, dict) or str(event.get("type")) not in ALLOWED_TYPES or "data" not in event:
        raise WebhookError("unknown event type or missing data field")
    return event


class WebhookHandler(BaseHTTPRequestHandler):
    secret: bytes = b""
    on_event: Callable[[dict[str, Any]], None] = staticmethod(lambda event: None)

    def do_POST(self) -> None:
        header = self.headers.get("Content-Length", "0")
        if not header.isdecimal():
            self._reply(400, "invalid Content-Length header")
            return
        length = int(header)
        if length > MAX_BODY_BYTES:
            self._reply(413, "the body is too large")
            return
        body = self.rfile.read(length)
        try:
            verify(self.secret, body, self.headers.get(SIGNATURE_HEADER, ""))
            event = parse_event(body)
        except WebhookError as error:
            self._reply(error.status, str(error))
            return
        self.on_event(event)
        self._reply(202, "accepted")

    @override
    def log_message(self, format: str, *args: object) -> None:
        return

    def _reply(self, status: int, message: str) -> None:
        payload = json.dumps({"status": message}, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class LoopbackServer(ThreadingHTTPServer):
    """HTTP server that starts at once. The standard one first asks DNS for the name of its own address."""

    @override
    def server_bind(self) -> None:
        TCPServer.server_bind(self)
        self.server_name, self.server_port = str(self.server_address[0]), int(self.server_address[1])


class LoopbackServerV6(LoopbackServer):
    address_family = socket.AF_INET6


def make_server(
    host: str,
    port: int,
    secret: bytes,
    on_event: Callable[[dict[str, Any]], None],
) -> ThreadingHTTPServer:
    if host not in LOOPBACK:
        raise ValueError(f"the receiver only binds to {', '.join(LOOPBACK)}; use a proxy for external access")
    handler = type(
        "BoundWebhookHandler",
        (WebhookHandler,),
        {"secret": secret, "on_event": staticmethod(on_event)},
    )
    return LOOPBACK[host]((host, port), handler)


LOOPBACK = {"127.0.0.1": LoopbackServer, "localhost": LoopbackServer, "::1": LoopbackServerV6}
