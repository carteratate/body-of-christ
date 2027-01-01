"""How the API recognises a visitor without an account: by a keyed hash of their IP
address, and by a hash of their guest session token. Neither is stored in the clear."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import logging

from fastapi import Request

from app.config import settings

logger = logging.getLogger(__name__)


def from_our_proxy(request: Request) -> bool:
    """Whether the request carries the secret our own web server sends."""
    supplied = request.headers.get("x-internal-secret")
    return bool(settings.internal_api_secret) and supplied is not None and hmac.compare_digest(
        supplied.encode("utf-8", "replace"), settings.internal_api_secret.encode())


def trusted_proxy_ip(request: Request) -> str | None:
    """The client IP our own proxy forwarded, as sent, or None when the request does not
    carry the proxy's secret or names no IP."""
    proxy_ip = request.headers.get("x-theocorpus-client-ip")
    if proxy_ip and from_our_proxy(request):
        return proxy_ip
    return None


def client_ip(request: Request) -> str:
    """The caller's IP for a rate limit. A malformed forwarded value is not used: each
    different one would otherwise get its own allowance."""
    if proxy_ip := trusted_proxy_ip(request):
        try:
            return str(ipaddress.ip_address(proxy_ip.strip()))
        except ValueError:
            logger.warning("trusted proxy supplied invalid client IP")
    return (request.client and request.client.host) or "unknown"


def hash_ip(ip: str) -> str:
    try:
        address = ipaddress.ip_address(ip.strip())
        # Temporary IPv6 interface addresses commonly rotate within the same
        # delegated network. Quota the network rather than each individual host.
        if isinstance(address, ipaddress.IPv6Address):
            ip = str(ipaddress.ip_network(f"{address}/64", strict=False).network_address) + "/64"
        else:
            ip = str(address)
    except ValueError:
        # Preserve stable behavior for framework test hosts or an unavailable IP.
        ip = ip.strip()
    secret = settings.guest_ip_hash_secret or settings.internal_api_secret
    if not secret:
        if settings.app_env != "development":
            raise RuntimeError("GUEST_IP_HASH_SECRET or INTERNAL_API_SECRET is required")
        secret = "theocorpus-development-only-guest-ip-key"
    return hmac.new(secret.encode(), ip.encode(), hashlib.sha256).hexdigest()


def hash_session_token(token: str) -> str:
    """`guest_trials.session_token_hash`: guest search writes it, the reader looks it up."""
    return hashlib.sha256(token.encode()).hexdigest()
