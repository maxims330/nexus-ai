"""Resolve client IPs without trusting spoofable X-Forwarded-For entries."""

from __future__ import annotations

import ipaddress


def _valid_ip(value: str | None) -> str | None:
    candidate = (value or "").strip()
    if not candidate:
        return None
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def resolve_client_ip(
    remote_addr: str | None,
    forwarded_for: str | None = None,
    *,
    trust_proxy: bool = False,
    trusted_hops: int = 1,
) -> str:
    """Resolve the client address using only the configured trusted proxy chain.

    The proxy appends its observed peer to X-Forwarded-For. With N trusted
    proxies, the client address is therefore N entries from the right.
    Invalid, incomplete, or malformed chains fall back to the socket peer.
    """
    peer = _valid_ip(remote_addr) or "unknown"
    if not trust_proxy:
        return peer

    try:
        hops = int(trusted_hops)
    except (TypeError, ValueError):
        return peer
    if hops < 1 or hops > 10:
        return peer

    chain = [part.strip() for part in (forwarded_for or "").split(",")]
    if not chain or any(not part for part in chain) or len(chain) <= hops:
        return peer

    candidate = _valid_ip(chain[-(hops + 1)])
    return candidate or peer
