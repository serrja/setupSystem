"""Normalized HTTPS origin, independent of paths and signed queries."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, HttpUrl

from setup_system.errors.catalog import ERROR_DOWNLOAD_ORIGIN_NOT_ALLOWED
from setup_system.sdk.errors import SetupError


class Origin(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    host: str
    port: int = 443

    @classmethod
    def from_url(cls, value: HttpUrl) -> Origin:
        if value.host is None:
            raise SetupError(ERROR_DOWNLOAD_ORIGIN_NOT_ALLOWED)
        return cls(host=value.host.lower(), port=value.port or 443)
