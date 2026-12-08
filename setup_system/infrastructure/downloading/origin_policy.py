"""Enforce the explicitly configured network trust boundary."""

from __future__ import annotations

from collections.abc import Iterable

from setup_system.errors.catalog import ERROR_DOWNLOAD_ORIGIN_NOT_ALLOWED
from setup_system.models.origin import Origin
from setup_system.sdk.errors import SetupError
from setup_system.types.release_url import ReleaseUrl


class OriginPolicy:
    def __init__(self, urls: Iterable[ReleaseUrl]) -> None:
        self.allowed = frozenset(Origin.from_url(url) for url in urls)

    def require(self, url: ReleaseUrl) -> None:
        if Origin.from_url(url) not in self.allowed:
            raise SetupError(ERROR_DOWNLOAD_ORIGIN_NOT_ALLOWED)
