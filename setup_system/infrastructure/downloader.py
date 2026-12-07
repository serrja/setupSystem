"""A wheel-only HTTP boundary. It neither installs packages nor loads plugins."""

from __future__ import annotations

import asyncio
import hashlib
import tempfile
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from setup_system.sdk.paths import AppPaths


class DownloadSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SETUP_SYSTEM_DOWNLOAD_", extra="forbid", hide_input_in_errors=True
    )

    allowed_hosts: tuple[str, ...] = Field(
        default=(
            "github.com",
            "release-assets.githubusercontent.com",
            "objects.githubusercontent.com",
        ),
        min_length=1,
    )
    timeout_seconds: float = Field(default=60, gt=0, allow_inf_nan=False)
    maximum_bytes: int = Field(default=128 * 1024 * 1024, gt=0)


class DownloadRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    url: str = Field(repr=False)
    filename: str
    expected_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class DownloadedWheel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    path: Path
    sha256: str
    size_bytes: int = Field(gt=0)


class DownloadError(RuntimeError):
    """A failed download never yields an apparently complete artifact."""


class WheelDownloader:
    def __init__(
        self, client: httpx.AsyncClient, paths: AppPaths, settings: DownloadSettings
    ) -> None:
        self._client = client
        self._paths = paths
        self._settings = settings

    async def download(self, request: DownloadRequest) -> DownloadedWheel:
        # Serialize path preparation/writes through a worker thread; own the thread
        # await so cancellation cannot race file cleanup with a still-running write.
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
            if not owner.cancelled():
                owner.exception()
            raise

    async def _download(self, request: DownloadRequest) -> DownloadedWheel:
        if (
            not request.filename.endswith(".whl")
            or request.filename in (".", "..")
            or "/" in request.filename
            or "\\" in request.filename
            or "\x00" in request.filename
            or not request.filename.isascii()
            or not all(character.isalnum() or character in "._-" for character in request.filename)
        ):
            raise DownloadError("Expected a plain wheel filename")

        preparing = asyncio.create_task(asyncio.to_thread(self._create_folder))
        try:
            folder = await asyncio.shield(preparing)
        except asyncio.CancelledError:
            folder = await preparing
            await asyncio.to_thread(folder.rmdir)
            raise
        partial = folder / "artifact.part"
        final = folder / request.filename
        complete = False
        digest = hashlib.sha256()
        size = 0
        try:
            async with asyncio.timeout(self._settings.timeout_seconds):
                async with self._response(request.url) as response:
                    response.raise_for_status()
                    if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                        raise DownloadError("Encoded HTTP responses are not accepted")
                    length = response.headers.get("Content-Length")
                    if length is not None and int(length) > self._settings.maximum_bytes:
                        raise DownloadError("Artifact exceeds the configured download budget")
                    async for chunk in response.aiter_raw(chunk_size=64 * 1024):
                        size += len(chunk)
                        if size > self._settings.maximum_bytes:
                            raise DownloadError("Artifact exceeds the configured download budget")
                        digest.update(chunk)
                        await self._file_call(self._append, partial, chunk)
            if size == 0:
                raise DownloadError("The downloaded artifact is empty")
            actual = digest.hexdigest()
            if request.expected_sha256 is not None and actual != request.expected_sha256:
                raise DownloadError("Artifact SHA-256 does not match the expected value")
            await self._file_call(self._publish, partial, final)
            complete = True
            return DownloadedWheel(path=final, sha256=actual, size_bytes=size)
        except (httpx.HTTPError, TimeoutError, ValueError, OSError) as error:
            raise DownloadError("Wheel download failed; inspect redacted diagnostics") from error
        finally:
            if not complete:
                await self._file_call(self._remove_partial, partial, final, folder)

    def _require_origin(self, source: str) -> None:
        try:
            url = urlsplit(source)
            port = url.port
        except ValueError as error:
            raise DownloadError("Invalid download URL") from error
        allowed = {host.lower() for host in self._settings.allowed_hosts}
        if (
            url.scheme != "https"
            or url.hostname is None
            or url.hostname.lower() not in allowed
            or url.username is not None
            or url.password is not None
            or url.fragment
            or port not in (None, 443)
        ):
            raise DownloadError("Download source is not an allowed HTTPS origin")

    @staticmethod
    def _require_fresh_signature(query: str) -> None:
        fields = {key.lower(): values[0] for key, values in parse_qs(query).items()}
        try:
            expires = None
            if "x-amz-date" in fields and "x-amz-expires" in fields:
                signed = datetime.strptime(fields["x-amz-date"], "%Y%m%dT%H%M%SZ").replace(
                    tzinfo=UTC
                )
                expires = signed + timedelta(seconds=int(fields["x-amz-expires"]))
            elif "sig" in fields and "se" in fields:
                expires = datetime.fromisoformat(fields["se"])
            if expires is not None and expires <= datetime.now(UTC):
                raise DownloadError("The signed download URL expired. Request a fresh link.")
        except (OverflowError, TypeError, ValueError):
            raise DownloadError("The signed URL has an invalid expiration") from None

    @asynccontextmanager
    async def _response(self, source: str) -> AsyncIterator[httpx.Response]:
        for _ in range(10):
            self._require_origin(source)
            self._require_fresh_signature(urlsplit(source).query)
            request = httpx.Request(
                "GET",
                source,
                headers={"Accept-Encoding": "identity"},
                extensions={"timeout": httpx.Timeout(self._settings.timeout_seconds).as_dict()},
            )
            response = await self._client.send(
                request,
                stream=True,
                auth=None,
                follow_redirects=False,
            )
            try:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("Location")
                    if location is None:
                        raise DownloadError("Artifact redirect is missing a destination")
                    source = urljoin(source, location)
                    continue
                yield response
                return
            finally:
                await response.aclose()
        raise DownloadError("Artifact exceeded the redirect limit")

    def _create_folder(self) -> Path:
        root = self._paths.cache_dir / "downloads"
        root.mkdir(parents=True, exist_ok=True)
        return Path(tempfile.mkdtemp(prefix="wheel-", dir=root))

    @staticmethod
    def _append(path: Path, chunk: bytes) -> None:
        with path.open("ab") as stream:
            stream.write(chunk)

    @staticmethod
    def _publish(partial: Path, final: Path) -> None:
        partial.replace(final)

    @staticmethod
    def _remove_partial(partial: Path, final: Path, folder: Path) -> None:
        partial.unlink(missing_ok=True)
        final.unlink(missing_ok=True)
        folder.rmdir()

    @staticmethod
    async def _file_call[T, **P](function: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T:
        task = asyncio.create_task(asyncio.to_thread(function, *args, **kwargs))
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            # Shielding alone is insufficient: wait for the filesystem operation
            # before the surrounding finally removes its output.
            await task
            raise


__all__ = [
    "DownloadError",
    "DownloadRequest",
    "DownloadSettings",
    "DownloadedWheel",
    "WheelDownloader",
]
