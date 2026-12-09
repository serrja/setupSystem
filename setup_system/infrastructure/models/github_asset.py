from __future__ import annotations

from pydantic import BaseModel


class GithubAsset(BaseModel):
    name: str
    browser_download_url: str
    digest: str | None = None
