from __future__ import annotations

from pydantic import BaseModel


class ReleaseAsset(BaseModel):
    name: str
    browser_download_url: str
    digest: str | None = None
