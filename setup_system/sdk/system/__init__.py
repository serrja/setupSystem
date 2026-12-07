"""System capability contracts supplied by extensions."""

from __future__ import annotations

from .download import GITHUB_RELEASE_HOSTS, DownloadPolicy, DownloadPort
from .github import GithubRelease
from .packages import PackageSelection
from .provider import Provider
from .providers import CapabilityRequest

__all__ = [
    "GITHUB_RELEASE_HOSTS",
    "CapabilityRequest",
    "DownloadPolicy",
    "DownloadPort",
    "GithubRelease",
    "PackageSelection",
    "Provider",
]
