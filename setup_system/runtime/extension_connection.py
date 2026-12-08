"""Own the current reviewed wheel until connection, replacement or shutdown."""

from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path
from uuid import UUID, uuid4

from setup_system.errors.catalog import (
    ERROR_DOWNLOAD_CHECKSUM_MISMATCH,
    ERROR_PACKAGE_REVIEW_REQUIRED,
)
from setup_system.infrastructure.downloading.wheel_downloader import WheelDownloader
from setup_system.infrastructure.packages import WheelInstaller
from setup_system.models.download_request import DownloadRequest
from setup_system.models.downloaded_wheel import DownloadedWheel
from setup_system.sdk.application import Download
from setup_system.sdk.errors import SetupError


def _digest(wheel: Path) -> str:
    with wheel.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class ExtensionConnection:
    def __init__(self, downloader: WheelDownloader, installer: WheelInstaller) -> None:
        self.downloader = downloader
        self.installer = installer
        self.lock = asyncio.Lock()
        self.pending: tuple[UUID, DownloadedWheel] | None = None

    async def download(self, source: str, sha256: str | None) -> Download:
        async with self.lock:
            request = DownloadRequest.from_source(source, sha256)
            await self._clear()
            artifact = await self.downloader.download(request)
            token = uuid4()
            self.pending = token, artifact
            return Download(
                id=token,
                filename=request.filename,
                sha256=artifact.sha256,
                size_bytes=artifact.size_bytes,
            )

    async def connect(self, download_id: UUID) -> None:
        async with self.lock:
            if self.pending is None or self.pending[0] != download_id:
                raise SetupError(ERROR_PACKAGE_REVIEW_REQUIRED)
            _, artifact = self.pending
            actual = await asyncio.to_thread(_digest, artifact.path)
            if actual != artifact.sha256:
                raise SetupError(ERROR_DOWNLOAD_CHECKSUM_MISMATCH)
            await self.installer.connect(artifact.path)
            await self._clear()

    async def _clear(self) -> None:
        if self.pending is not None:
            _, artifact = self.pending
            await self.downloader.discard(artifact)
            self.pending = None

    async def close(self) -> None:
        async with self.lock:
            await self._clear()
