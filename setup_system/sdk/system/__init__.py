"""System capability contracts supplied by extensions."""

from __future__ import annotations

from setup_system.sdk.models.download_policy import DownloadPolicy
from setup_system.sdk.models.github_release import GithubRelease

from .download import DownloadPort
from .packages import PackageSelection
from .provider import Provider
from .providers import CapabilityRequest

__all__ = (
    "CapabilityRequest",
    "DownloadPolicy",
    "DownloadPort",
    "GithubRelease",
    "PackageSelection",
    "Provider",
)
