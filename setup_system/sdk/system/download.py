"""Origin, integrity and bounded-read contracts for artifact downloads."""

from __future__ import annotations

import math
from typing import Protocol, Self
from urllib.parse import urlsplit

from pydantic import model_validator

from setup_system.sdk._validation import Inputs
from setup_system.sdk.system.download_errors import DownloadFailure

GITHUB_RELEASE_HOSTS = frozenset(
    {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
)


class DownloadError(RuntimeError):
    """Transport diagnostics retain only an approved origin and numeric HTTP status."""

    def __init__(
        self, kind: DownloadFailure, *, host: str | None = None, status: int | None = None
    ) -> None:
        self.kind = kind
        self.host = host
        self.status = status
        detail = {
            DownloadFailure.URL: "HTTPS origin or redirect is not allowed",
            DownloadFailure.HTTP: f"HTTP {status}",
            DownloadFailure.NETWORK: "Network transport failed",
            DownloadFailure.TLS: "TLS handshake failed",
            DownloadFailure.DNS: "Hostname resolution failed",
            DownloadFailure.TIMEOUT: "Download timed out",
            DownloadFailure.DIGEST: "response digest differs from the approved release",
            DownloadFailure.SIZE: "response exceeds its size limit",
        }[kind]
        super().__init__(detail + (f" from {host}" if host else ""))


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


class DownloadPolicy(Inputs):
    allowed_hosts: frozenset[str]
    max_bytes: int
    timeout: float
    total_timeout: float = 600
    follow_redirects: bool = True

    @model_validator(mode="after")
    def validate_policy(self) -> Self:
        if (
            type(self.max_bytes) is not int
            or self.max_bytes <= 0
            or isinstance(self.timeout, bool)
            or not math.isfinite(self.timeout)
            or self.timeout <= 0
            or isinstance(self.total_timeout, bool)
            or not math.isfinite(self.total_timeout)
            or self.total_timeout <= 0
        ):
            raise ValueError("Download bounds must be finite and positive")
        if not self.allowed_hosts or any(
            not isinstance(host, str)
            or validate_https_url("https://" + host, self.allowed_hosts) != host
            for host in self.allowed_hosts
        ):
            raise ValueError("Download origins must be explicit HTTPS hostnames")
        return self


class DownloadPort(Protocol):
    async def read(self, url: str, policy: DownloadPolicy, digest: str | None = None) -> bytes: ...
