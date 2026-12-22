"""Keeps the link checker away from internal addresses.

The URLs come from organisations, and the form returns the status code to the
user, so without this check the backend could be used to probe the cluster.
"""

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit

from app.core.settings import Settings

ALLOWED_PORTS = (None, 80, 443)


def site_base_url() -> str:
    return Settings().preview_url


def own_host() -> str:
    return urlsplit(site_base_url()).hostname or ""


async def resolve_host(host: str) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]


def _is_public(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return ip.is_global and not ip.is_multicast


async def is_allowed(url: str, allowed_host: str) -> bool:
    """Whether ``url`` may be requested: http(s) to a public address, or to our
    own site (``allowed_host``), which is ``localhost`` in development."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    if parts.hostname == allowed_host:
        return True
    if port not in ALLOWED_PORTS:
        return False
    try:
        addresses = await resolve_host(parts.hostname)
    except (OSError, UnicodeError):
        return False
    return bool(addresses) and all(_is_public(address) for address in addresses)
