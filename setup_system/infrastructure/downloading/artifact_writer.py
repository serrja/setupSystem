"""Own each temporary wheel directory through close, publish and cancellation."""

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import AsyncIterator, Awaitable
from contextlib import suppress
from pathlib import Path
from uuid import uuid4

import aiofiles
import aiofiles.os

from setup_system.errors.catalog import (
    ERROR_DOWNLOAD_BUDGET_EXCEEDED,
    ERROR_DOWNLOAD_CHECKSUM_MISMATCH,
    ERROR_DOWNLOAD_FAILED,
)
from setup_system.infrastructure.owned_task import run_owned
from setup_system.models.download_request import DownloadRequest
from setup_system.models.downloaded_wheel import DownloadedWheel
from setup_system.sdk.errors import SetupError


async def _finish_file_call[T](operation: Awaitable[T]) -> T:
    task = asyncio.ensure_future(operation)
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        # aiofiles delegates to an executor. Wait for the operation to release its resource.
        await task
        raise


class ArtifactWriter:
    def __init__(self, root: Path, maximum_bytes: int) -> None:
        self.root = root
        self.maximum_bytes = maximum_bytes

    async def discard(self, artifact: DownloadedWheel) -> None:
        async def remove() -> None:
            with suppress(FileNotFoundError):
                await aiofiles.os.unlink(artifact.path)
            with suppress(FileNotFoundError):
                await aiofiles.os.rmdir(artifact.path.parent)

        await run_owned(remove(), cancel_operation=False)

    async def store(
        self, request: DownloadRequest, chunks: AsyncIterator[bytes]
    ) -> DownloadedWheel:
        return await run_owned(
            self._store(request, chunks), cancel_operation=True, discard_result=self.discard
        )

    async def _store(
        self, request: DownloadRequest, chunks: AsyncIterator[bytes]
    ) -> DownloadedWheel:
        folder = self.root / f"wheel-{uuid4().hex}"
        partial = folder / "artifact.part"
        final = folder / request.filename
        digest = hashlib.sha256()
        size = 0
        owned = False
        complete = False
        failure: BaseException | None = None

        async def create() -> None:
            nonlocal owned
            await aiofiles.os.makedirs(self.root, exist_ok=True)
            await aiofiles.os.mkdir(folder, mode=0o700)
            owned = True

        try:
            await _finish_file_call(create())
            # Finish opening the file even when cancelled, so __aexit__ can close it.
            context = aiofiles.open(partial, "xb")
            opening = asyncio.ensure_future(context.__aenter__())
            try:
                stream = await asyncio.shield(opening)
                async for chunk in chunks:
                    size += len(chunk)
                    if size > self.maximum_bytes:
                        raise SetupError(ERROR_DOWNLOAD_BUDGET_EXCEEDED)
                    digest.update(chunk)
                    await _finish_file_call(stream.write(chunk))
            finally:
                await opening
                await _finish_file_call(context.__aexit__(None, None, None))
            if not size:
                raise SetupError(ERROR_DOWNLOAD_FAILED, "Artifact is empty")
            actual = digest.hexdigest()
            if request.expected_sha256 is not None and actual != request.expected_sha256:
                raise SetupError(ERROR_DOWNLOAD_CHECKSUM_MISMATCH)
            await _finish_file_call(aiofiles.os.replace(partial, final))
            result = DownloadedWheel(path=final, sha256=actual, size_bytes=size)
            complete = True
            return result
        except BaseException as error:
            failure = error
            raise
        finally:
            if owned and not complete:
                try:
                    for file in (partial, final):
                        with suppress(FileNotFoundError):
                            await aiofiles.os.unlink(file)
                    await aiofiles.os.rmdir(folder)
                except OSError:
                    if failure is None:
                        raise
                    failure.add_note("Could not remove the temporary wheel directory.")
