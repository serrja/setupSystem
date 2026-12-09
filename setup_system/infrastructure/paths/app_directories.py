"""Resolve app-private paths independently of target-user operations."""

from __future__ import annotations

from setup_system.configuration import Settings
from setup_system.errors.catalog import ERROR_CONFIGURATION_VALUE_INVALID
from setup_system.sdk.configuration import validate_plugin_id
from setup_system.sdk.errors import SetupError
from setup_system.sdk.paths import AppPaths, UserPaths

APP_NAME = "setup-system"


def app_paths(settings: Settings, user: UserPaths | None) -> AppPaths:
    if user is None:
        paths = {
            "SETUP_SYSTEM_CONFIG_DIR": settings.config_dir,
            "SETUP_SYSTEM_DATA_DIR": settings.data_dir,
            "SETUP_SYSTEM_CACHE_DIR": settings.cache_dir,
        }
        missing = [key for key, path in paths.items() if path is None]
        if missing:
            raise SetupError(ERROR_CONFIGURATION_VALUE_INVALID, "Missing: " + ", ".join(missing))
        assert (
            settings.config_dir is not None
            and settings.data_dir is not None
            and settings.cache_dir is not None
        )
        return AppPaths(
            config_dir=settings.config_dir, data_dir=settings.data_dir, cache_dir=settings.cache_dir
        )
    return AppPaths(
        config_dir=settings.config_dir or (user.config_dir / APP_NAME),
        data_dir=settings.data_dir or (user.data_dir / APP_NAME),
        cache_dir=settings.cache_dir or (user.cache_dir / APP_NAME),
    )


def plugin_paths(paths: AppPaths, plugin_id: str) -> AppPaths:
    name = validate_plugin_id(plugin_id)
    return AppPaths(
        config_dir=paths.config_dir / "plugins" / name,
        data_dir=paths.data_dir / "plugins" / name,
        cache_dir=paths.cache_dir / "plugins" / name,
    )
