"""Validate release wheel identity before opening a network connection."""

from __future__ import annotations

from pathlib import PurePosixPath
from urllib.parse import unquote

from pydantic import BaseModel, ConfigDict, Field

from setup_system.types.release_url import ReleaseUrl, release_url
from setup_system.types.sha256_digest import Sha256Digest
from setup_system.types.wheel_filename import WheelFilename


class DownloadRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", hide_input_in_errors=True)

    url: ReleaseUrl = Field(repr=False)
    filename: WheelFilename
    expected_sha256: Sha256Digest | None = None

    @classmethod
    def from_source(cls, source: str, expected_sha256: str | None) -> DownloadRequest:
        url = release_url.validate_python(source)
        filename = unquote(PurePosixPath(url.path or "").name)
        return cls(url=url, filename=filename, expected_sha256=expected_sha256)
