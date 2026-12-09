"""Adapt GitHub's published release metadata to an extension's release contract."""

from __future__ import annotations

import re
from collections import Counter

from setup_system.infrastructure.models.github_release import GithubRelease
from setup_system.sdk.models.release_info import ReleaseInfo


def release_info(metadata: bytes, repository: str) -> ReleaseInfo:
    fields = GithubRelease.model_validate_json(metadata)
    counts = Counter(asset.name for asset in fields.assets)
    assets = {}
    base = f"https://github.com/{repository}/releases/download/{fields.tag_name}/"
    for asset in fields.assets:
        digest = asset.digest
        if (
            counts[asset.name] == 1
            and asset.browser_download_url == base + asset.name
            and digest is not None
            and re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
        ):
            assets[asset.name] = (asset.browser_download_url, digest.removeprefix("sha256:"))
    return ReleaseInfo(
        draft=fields.draft,
        prerelease=fields.prerelease,
        tag_name=fields.tag_name,
        published_at=fields.published_at,
        assets=assets,
    )
