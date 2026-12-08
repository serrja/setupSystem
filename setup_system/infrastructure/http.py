"""Read bounded HTTPS responses from explicitly allowed public origins."""

from __future__ import annotations

import hashlib
import hmac
import re
import socket
import ssl
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import urljoin

import anyio
import httpx
from pydantic import TypeAdapter
from tenacity import AsyncRetrying, retry_if_exception, stop_after_attempt, wait_exponential

from setup_system.configuration import defaults
from setup_system.infrastructure.downloading.https_url import validate_https_url
from setup_system.sdk.enums.download_failure import DownloadFailure
from setup_system.sdk.errors.download import DownloadError
from setup_system.sdk.models.download_policy import DownloadPolicy
from setup_system.sdk.types import PositiveIntValue

_budget = TypeAdapter(PositiveIntValue)

USER_AGENT = "setupSystem"


def _temporary(error: BaseException) -> bool:
    return isinstance(
        error, (httpx.TimeoutException, httpx.ReadError, httpx.RemoteProtocolError)
    ) or (isinstance(error, DownloadError) and error.status in {408, 429, 502, 503, 504})


def network_failure(failure: BaseException) -> DownloadFailure:
    if isinstance(failure, (TimeoutError, httpx.TimeoutException)):
        return DownloadFailure.TIMEOUT
    if isinstance(failure, ssl.SSLError):
        return DownloadFailure.TLS
    if isinstance(failure, socket.gaierror):
        return DownloadFailure.DNS
    return DownloadFailure.NETWORK


class DownloadClient:
    """Reuse an anonymous HTTP transport for bounded idempotent reads."""

    def __init__(
        self, client: httpx.AsyncClient, budget: int = defaults.ARTIFACT_TRANSFER_BUDGET
    ) -> None:
        self.client = client
        self.budget = _budget.validate_python(budget)
        self._available = self.budget
        self._condition = anyio.Condition()

    async def read(self, url: str, policy: DownloadPolicy, digest: str | None = None) -> bytes:
        if digest is not None and not re.fullmatch("[a-f0-9]{64}", digest):
            raise ValueError("Invalid expected SHA-256")
        if policy.max_bytes > self.budget:
            raise DownloadError(DownloadFailure.SIZE)
        host = validate_https_url(url, policy.allowed_hosts)
        try:
            with anyio.fail_after(policy.total_timeout):
                async with self._condition:
                    while self._available < policy.max_bytes:
                        await self._condition.wait()
                    self._available -= policy.max_bytes
                try:
                    async for attempt in AsyncRetrying(
                        retry=retry_if_exception(_temporary),
                        stop=stop_after_attempt(defaults.DOWNLOAD_MAX_ATTEMPTS),
                        wait=wait_exponential(
                            multiplier=defaults.DOWNLOAD_RETRY_DELAY,
                            max=defaults.DOWNLOAD_MAX_DELAY,
                        ),
                        reraise=True,
                    ):
                        with attempt:
                            return await self._read(url, policy, digest)
                finally:
                    with anyio.CancelScope(shield=True):
                        async with self._condition:
                            self._available += policy.max_bytes
                            self._condition.notify_all()
        except (httpx.HTTPError, OSError) as failure:
            raise DownloadError(network_failure(failure), host=host) from failure
        raise RuntimeError("Download retry finished without a response")

    async def _read(self, url: str, policy: DownloadPolicy, digest: str | None) -> bytes:
        for _ in range(defaults.DOWNLOAD_REDIRECT_LIMIT + 1):
            host = validate_https_url(url, policy.allowed_hosts)
            # Construct each request without client credentials, cookies or auth headers.
            request = httpx.Request(
                "GET",
                url,
                headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"},
                extensions={"timeout": httpx.Timeout(policy.timeout).as_dict()},
            )
            response = await self.client.send(
                request, stream=True, follow_redirects=False, auth=None
            )
            try:
                if response.is_redirect and policy.follow_redirects:
                    location = response.headers.get("Location")
                    if not location:
                        raise DownloadError(DownloadFailure.URL)
                    url = urljoin(url, location)
                    continue
                if response.status_code != 200:
                    raise DownloadError(
                        DownloadFailure.HTTP, host=host, status=response.status_code
                    )
                data = bytearray()
                async for block in response.aiter_raw(
                    min(defaults.ARTIFACT_TRANSFER_CHUNK, policy.max_bytes + 1)
                ):
                    if len(data) + len(block) > policy.max_bytes:
                        raise DownloadError(DownloadFailure.SIZE, host=host)
                    data.extend(block)
                if digest and not hmac.compare_digest(hashlib.sha256(data).hexdigest(), digest):
                    raise DownloadError(DownloadFailure.DIGEST, host=host)
                return bytes(data)
            finally:
                with anyio.CancelScope(shield=True):
                    await response.aclose()
        raise DownloadError(DownloadFailure.URL)


# The shared per-worker budget accommodates the reviewed package and model archives.


@asynccontextmanager
async def download_session(
    budget: int = defaults.ARTIFACT_SESSION_BUDGET,
) -> AsyncIterator[DownloadClient]:
    async with httpx.AsyncClient(trust_env=False) as client:
        yield DownloadClient(client, budget)
