"""Orchestrate the transfer and publication of a verified wheel."""

from __future__ import annotations

import asyncio

import httpx

from setup_system.errors.catalog import ERROR_DOWNLOAD_FAILED
from setup_system.infrastructure.downloading.artifact_writer import ArtifactWriter
from setup_system.infrastructure.downloading.http_transport import HttpTransport
from setup_system.infrastructure.downloading.retry_policy import RetryPolicy
from setup_system.models.download_request import DownloadRequest
from setup_system.models.downloaded_wheel import DownloadedWheel
from setup_system.sdk.errors import SetupError


class WheelDownloader:
    def __init__(self, http: HttpTransport, writer: ArtifactWriter, retry: RetryPolicy) -> None:
        self.http = http
        self.writer = writer
        self.retry = retry

    async def _download(self, request: DownloadRequest) -> DownloadedWheel:
        artifact = None
        complete = False
        try:
            async with asyncio.timeout(self.http.settings.timeout_seconds):
                async for attempt in self.retry.attempts():
                    with attempt:
                        async with self.http.open(request.url) as response:
                            artifact = await self.writer.store(
                                request, response.aiter_raw(self.http.settings.chunk_bytes)
                            )
                        complete = True
                        return artifact
        except (httpx.HTTPError, TimeoutError, OSError) as error:
            raise SetupError(ERROR_DOWNLOAD_FAILED) from error
        finally:
            if artifact is not None and not complete:
                await self.discard(artifact)
        raise SetupError(ERROR_DOWNLOAD_FAILED)

    async def discard(self, artifact: DownloadedWheel) -> None:
        await self.writer.discard(artifact)

    async def download(self, request: DownloadRequest) -> DownloadedWheel:
        owner = asyncio.create_task(self._download(request))
        try:
            return await asyncio.shield(owner)
        except asyncio.CancelledError:
            owner.cancel()
            while not owner.done():
                try:
                    await asyncio.shield(owner)
                except asyncio.CancelledError:
                    continue
                except Exception:
                    break
            if not owner.cancelled() and owner.exception() is None:
                cleanup = asyncio.create_task(self.discard(owner.result()))
                while not cleanup.done():
                    try:
                        await asyncio.shield(cleanup)
                    except asyncio.CancelledError:
                        continue
                cleanup.result()
            raise
