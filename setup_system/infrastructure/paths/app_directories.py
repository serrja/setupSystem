"""Resolve app-private paths independently of target-user operations."""

from __future__ import annotations

from platformdirs import PlatformDirs

from setup_system.configuration import Settings
from setup_system.configuration.defaults import APP_NAME
from setup_system.sdk.configuration import validate_plugin_id
from setup_system.sdk.paths import AppPaths, UserPaths


def app_paths(settings: Settings, user: UserPaths | None) -> AppPaths:
    fallback = PlatformDirs(APP_NAME, appauthor=False, ensure_exists=False)
    return AppPaths(
        config_dir=settings.config_dir
        or (user.config_dir / APP_NAME if user is not None else fallback.user_config_path),
        data_dir=settings.data_dir
        or (user.data_dir / APP_NAME if user is not None else fallback.user_data_path),
        cache_dir=settings.cache_dir
        or (user.cache_dir / APP_NAME if user is not None else fallback.user_cache_path),
    )


def plugin_paths(paths: AppPaths, plugin_id: str) -> AppPaths:
    name = validate_plugin_id(plugin_id)
    return AppPaths(
        config_dir=paths.config_dir / "plugins" / name,
        data_dir=paths.data_dir / "plugins" / name,
        cache_dir=paths.cache_dir / "plugins" / name,
    )
