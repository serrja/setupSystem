"""Portable contract for bounded extension artifact downloads."""

from __future__ import annotations

from typing import Protocol

from setup_system.sdk.models.download_policy import DownloadPolicy


class DownloadPort(Protocol):
    async def read(self, url: str, policy: DownloadPolicy, digest: str | None = None) -> bytes: ...
