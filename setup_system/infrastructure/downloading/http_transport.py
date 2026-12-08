"""An anonymous streaming HTTPS GET with explicit redirect handling."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import urljoin

import httpx
from pydantic import ValidationError

from setup_system.configuration.download_settings import DownloadSettings
from setup_system.errors.catalog import ERROR_DOWNLOAD_FAILED, ERROR_DOWNLOAD_ORIGIN_NOT_ALLOWED
from setup_system.infrastructure.downloading.origin_policy import OriginPolicy
from setup_system.sdk.errors import SetupError
from setup_system.types.release_url import ReleaseUrl, release_url


class HttpTransport:
    def __init__(
        self, client: httpx.AsyncClient, origins: OriginPolicy, settings: DownloadSettings
    ) -> None:
        self.client = client
        self.origins = origins
        self.settings = settings

    @asynccontextmanager
    async def open(self, url: ReleaseUrl) -> AsyncIterator[httpx.Response]:
        for hop in range(self.settings.redirect_limit + 1):
            self.origins.require(url)
            request = httpx.Request(
                "GET",
                str(url),
                headers={"Accept-Encoding": "identity"},
                extensions={"timeout": httpx.Timeout(self.settings.timeout_seconds).as_dict()},
            )
            response = await self.client.send(
                request, stream=True, auth=None, follow_redirects=False
            )
            try:
                if response.has_redirect_location:
                    if hop == self.settings.redirect_limit:
                        raise SetupError(
                            ERROR_DOWNLOAD_FAILED, "Artifact exceeded the redirect limit"
                        )
                    try:
                        url = release_url.validate_python(
                            urljoin(str(url), response.headers["location"])
                        )
                    except ValidationError as error:
                        raise SetupError(ERROR_DOWNLOAD_ORIGIN_NOT_ALLOWED) from error
                    continue
                response.raise_for_status()
                if response.status_code != 200:
                    raise SetupError(ERROR_DOWNLOAD_FAILED, "Expected a complete HTTP response")
                if response.headers.get("content-encoding", "identity").lower() != "identity":
                    raise SetupError(
                        ERROR_DOWNLOAD_FAILED, "Encoded HTTP responses are not accepted"
                    )
                yield response
                return
            finally:
                await response.aclose()
        raise SetupError(ERROR_DOWNLOAD_FAILED)
