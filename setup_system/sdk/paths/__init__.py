"""Path data provided by the host or a platform extension."""

from __future__ import annotations

from setup_system.sdk.models.app_paths import AppPaths
from setup_system.sdk.models.user_paths import UserPaths

from .active_paths import (
    application_paths,
    require_user_paths,
    user_paths,
    using_paths,
    using_user_paths,
)

__all__ = (
    "AppPaths",
    "UserPaths",
    "application_paths",
    "require_user_paths",
    "user_paths",
    "using_paths",
    "using_user_paths",
)
