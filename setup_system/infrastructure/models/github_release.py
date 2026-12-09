from __future__ import annotations

from pydantic import BaseModel, StrictBool

from setup_system.infrastructure.models.github_asset import GithubAsset


class GithubRelease(BaseModel):
    draft: StrictBool
    prerelease: StrictBool
    tag_name: str
    published_at: str
    assets: tuple[GithubAsset, ...]
