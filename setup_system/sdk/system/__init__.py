"""System capability contracts supplied by extensions."""

from __future__ import annotations

from setup_system.sdk.models.capability_request import CapabilityRequest
from setup_system.sdk.models.download_policy import DownloadPolicy
from setup_system.sdk.models.package_selection import PackageSelection

from .download import DownloadPort
from .provider import Provider

__all__ = (
    "CapabilityRequest",
    "DownloadPolicy",
    "DownloadPort",
    "PackageSelection",
    "Provider",
)
