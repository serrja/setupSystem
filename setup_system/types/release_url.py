"""One URL syntax policy for public release artifacts."""

from __future__ import annotations

from typing import Annotated

from pydantic import AfterValidator, HttpUrl, TypeAdapter

from setup_system.errors.catalog import ERROR_DOWNLOAD_ORIGIN_NOT_ALLOWED
from setup_system.sdk.errors import invalid


def _safe_https(value: HttpUrl) -> HttpUrl:
    if (
        value.scheme != "https"
        or value.username is not None
        or value.password is not None
        or value.fragment is not None
    ):
        raise invalid(ERROR_DOWNLOAD_ORIGIN_NOT_ALLOWED)
    return value


ReleaseUrl = Annotated[HttpUrl, AfterValidator(_safe_https)]
release_url = TypeAdapter[ReleaseUrl](ReleaseUrl)
