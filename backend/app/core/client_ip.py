"""Resolve client addresses without trusting arbitrary forwarded headers."""

import ipaddress

from fastapi import Request

from app.core.config import settings


def client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    if peer not in settings.trusted_proxy_ips:
        return peer

    forwarded = request.headers.get("x-forwarded-for", "")
    candidate = forwarded.split(",", 1)[0].strip()
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return peer

