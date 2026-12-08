"""Validate external URL text against the owning operation's HTTPS allowlist."""

from __future__ import annotations

from urllib.parse import urlsplit

from setup_system.sdk.enums.download_failure import DownloadFailure
from setup_system.sdk.errors.download import DownloadError


def validate_https_url(url: str, allowed_hosts: frozenset[str]) -> str:
    """Return the HTTPS hostname without retaining a path, query or credentials."""
    try:
        if not isinstance(url, str) or not 0 < len(url) <= 16384:
            raise ValueError
        if any(c.isspace() or ord(c) < 32 or 127 <= ord(c) < 160 for c in url):
            raise ValueError
        parts = urlsplit(url)
        host = parts.hostname
        if (
            parts.scheme != "https"
            or not host
            or parts.username is not None
            or parts.password is not None
            or parts.port not in (None, 443)
            or host not in allowed_hosts
        ):
            raise ValueError
    except (TypeError, ValueError):
        raise DownloadError(DownloadFailure.URL) from None
    return host
