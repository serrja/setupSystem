"""One current-user platformdirs boundary, with minimal XDG corrections.

No arbitrary target-user API is claimed. Resolve before elevation. The snapshot
must be captured from the same current process immediately before this call.
Linux session validation and ownership authorization are not path calculations.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from pathlib import Path

from platformdirs import PlatformDirs

from setup_system.sdk.settings import validate_plugin_id

from .models import AppPaths, AppPathSettings, UserPaths

_APP_NAME = "setup-system"


def _xdg(snapshot: Mapping[str, str], key: str, default: Path, candidate: Path) -> Path:
    raw = snapshot.get(key)
    if raw:
        value = Path(raw)
        if value.is_absolute():
            return value
    # Some platformdirs versions accept relative XDG overrides. Ignore those,
    # never resolve against cwd, and never modify the process environment.
    return candidate if candidate == default else default


def _app_path(root: Path, candidate: Path) -> Path:
    expected = root / _APP_NAME
    return candidate if candidate == expected else expected


class PathService:
    def current_user(self) -> UserPaths:
        """Resolve the current user's paths for standalone tools."""
        return self.resolve_current(os.environ)[0]

    def resolve_xdg(self, home: Path, snapshot: Mapping[str, str]) -> UserPaths:
        """Resolve XDG paths from a caller-verified account and environment."""
        return self._xdg_user(home, snapshot, None)

    @staticmethod
    def _xdg_user(
        home: Path,
        snapshot: Mapping[str, str],
        dirs: PlatformDirs | None,
    ) -> UserPaths:
        config, data = home / ".config", home / ".local/share"
        cache, state = home / ".cache", home / ".local/state"
        return UserPaths(
            home=home,
            config_dir=_xdg(
                snapshot, "XDG_CONFIG_HOME", config, dirs.user_config_path if dirs else config
            ),
            data_dir=_xdg(snapshot, "XDG_DATA_HOME", data, dirs.user_data_path if dirs else data),
            cache_dir=_xdg(
                snapshot, "XDG_CACHE_HOME", cache, dirs.user_cache_path if dirs else cache
            ),
            state_dir=_xdg(
                snapshot, "XDG_STATE_HOME", state, dirs.user_state_path if dirs else state
            ),
            uses_xdg=True,
        )

    def resolve_current(
        self, snapshot: Mapping[str, str], *, settings: AppPathSettings | None = None
    ) -> tuple[UserPaths, AppPaths]:
        """Return current-user and app roots without creating directories.

        The return is a fixed pair of contexts, not an optional collection query.
        snapshot is not a request to impersonate an arbitrary account.
        """
        options = settings if settings is not None else AppPathSettings()
        home = Path.home()
        user_dirs = PlatformDirs(appname=None, appauthor=False, ensure_exists=False)
        app_dirs = PlatformDirs(appname=_APP_NAME, appauthor=False, ensure_exists=False)
        uses_xdg = sys.platform not in ("win32", "darwin")
        if uses_xdg:
            supplied_home = snapshot.get("HOME")
            if supplied_home and Path(supplied_home) != home:
                raise ValueError("Snapshot HOME does not describe the current user context")
            user = self._xdg_user(home, snapshot, user_dirs)
            defaults = AppPaths(
                config_dir=_app_path(user.config_dir, app_dirs.user_config_path),
                data_dir=_app_path(user.data_dir, app_dirs.user_data_path),
                cache_dir=_app_path(user.cache_dir, app_dirs.user_cache_path),
            )
        else:
            user = UserPaths(
                home=home,
                config_dir=user_dirs.user_config_path,
                data_dir=user_dirs.user_data_path,
                cache_dir=user_dirs.user_cache_path,
                state_dir=user_dirs.user_state_path,
                uses_xdg=False,
            )
            defaults = AppPaths(
                config_dir=app_dirs.user_config_path,
                data_dir=app_dirs.user_data_path,
                cache_dir=app_dirs.user_cache_path,
            )
        app = AppPaths(
            config_dir=(
                options.config_dir if options.config_dir is not None else defaults.config_dir
            ),
            data_dir=options.data_dir if options.data_dir is not None else defaults.data_dir,
            cache_dir=options.cache_dir if options.cache_dir is not None else defaults.cache_dir,
        )
        return user, app

    def for_plugin(self, paths: AppPaths, plugin_id: str) -> AppPaths:
        """Own app directories, NOT the configuration paths of Git/Docker/Zsh."""
        identity = validate_plugin_id(plugin_id)
        return AppPaths(
            config_dir=paths.config_dir / "plugins" / identity,
            data_dir=paths.data_dir / "plugins" / identity,
            cache_dir=paths.cache_dir / "plugins" / identity,
        )
