"""Resolve client addresses without trusting arbitrary forwarded headers."""

import ipaddress

from fastapi import Request

from app.core.config import settings


def client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    if peer not in settings.trusted_proxy_ips:
        return peer

    # Proxies append the address they saw, so only the right-most entry that is
    # not itself a trusted proxy is reliable. Anything to its left was supplied by the client.
    resolved = peer
    for candidate in reversed(",".join(request.headers.getlist("x-forwarded-for")).split(",")):
        try:
            address = str(ipaddress.ip_address(candidate.strip()))
        except ValueError:
            break
        resolved = address
        if address not in settings.trusted_proxy_ips:
            break
    return resolved

