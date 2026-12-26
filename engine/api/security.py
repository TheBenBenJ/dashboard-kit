"""Access control, anti-DNS-rebinding, CSRF checks, and HTTP response helpers."""

from __future__ import annotations

import hmac
import ipaddress
import json
import os
import urllib.parse
from collections.abc import Collection
from typing import Any

from api.state import ALLOWED_POST_PATHS, HeaderReader, HttpHandler
from core.owner import owner

# Tailscale VPN address ranges (only devices belonging to the owner's account).
TAILSCALE_NETS = [
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("fd7a:115c:a1e0::/48"),
]

# Hostnames accepted in the Host header in addition to loopback and Tailscale IPs.
ALLOWED_HOSTS = {"localhost", *owner().hosts}

# Behind a gate that asks for a password (dashboard-kit), the network proves nothing: another account of the same
# machine also comes from loopback. The gate gives this key at start and sends it with every request.
GATE_KEY = os.environ.get("DASHBOARD_GATE_KEY", "")
GATE_HEADER = "X-Dashboard-Gate"


def is_known_host(headers: HeaderReader) -> bool:
    """Reject foreign Host headers to prevent DNS rebinding (even on GET requests)."""
    try:
        host = urllib.parse.urlsplit("//" + (headers.get("Host") or "")).hostname or ""
        if host in ALLOWED_HOSTS:
            return True
        addr = ipaddress.ip_address(host)
        return addr.is_loopback or any(addr in net for net in TAILSCALE_NETS)
    except ValueError:
        return False


def comes_through_gate(headers: HeaderReader, key: str = GATE_KEY) -> bool:
    """Whether the request carries the gate's key; always true when no gate stands in front."""
    return not key or hmac.compare_digest((headers.get(GATE_HEADER) or "").encode(), key.encode())


def is_private_request(client_ip: str, headers: HeaderReader) -> bool:
    """Allow only loopback and Tailscale clients with a valid Host header."""
    if not is_known_host(headers) or not comes_through_gate(headers):
        return False
    try:
        addr = ipaddress.ip_address(client_ip.split("%")[0])
        if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
            addr = addr.ipv4_mapped
        return addr.is_loopback or any(addr in net for net in TAILSCALE_NETS)
    except ValueError:
        return False


def is_same_origin(headers: HeaderReader) -> bool:
    """Allow absent Origin (non-browser clients) or exact http(s)://<Host> match."""
    host = headers.get("Host") or ""
    return headers.get("Origin") in (None, "http://" + host, "https://" + host)


def is_allowed_post(handler: HttpHandler, allowed_paths: Collection[str] = ALLOWED_POST_PATHS) -> bool:
    """Verify private network, Host, Origin, X-Dashboard: 1 header, and route whitelist."""
    return (
        handler.is_private()
        and is_same_origin(handler.headers)
        and handler.headers.get("X-Dashboard") == "1"
        and handler.path in allowed_paths
    )


def send_bytes(
    handler: HttpHandler, code: int, body: bytes, content_type: str = "application/json; charset=utf-8"
) -> None:
    """Write a non-cached HTTP response."""
    handler.send_response(code)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


def send_json(handler: HttpHandler, code: int, payload: Any, **dump_kwargs: Any) -> None:
    """Serialize payload as UTF-8 JSON and send it via handler.reply."""
    dump_kwargs.setdefault("ensure_ascii", False)
    handler.reply(code, json.dumps(payload, **dump_kwargs).encode())
