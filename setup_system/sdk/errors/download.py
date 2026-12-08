"""Typed resource transfer failures."""

from __future__ import annotations

from setup_system.sdk.enums.download_failure import DownloadFailure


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
