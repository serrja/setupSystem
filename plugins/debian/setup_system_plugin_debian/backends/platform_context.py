"""Resolve a single verified Debian account and its process environment."""

from __future__ import annotations

import os
import pwd
from collections.abc import Iterable, Mapping
from pathlib import Path

from pydantic import ValidationError
from setup_system_plugin_debian.configuration import platform_defaults as defaults

from setup_system.sdk.environment import PlatformContext
from setup_system.sdk.paths import UserPaths
from setup_system.sdk.types import absolute_path


def _directory(snapshot: Mapping[str, str], key: str, home: Path) -> Path:
    raw = snapshot.get(key)
    if raw:
        try:
            return absolute_path.validate_python(raw)
        except ValidationError:
            pass
    return home / defaults.XDG_DIRECTORIES[key]


class DebianEnvironment:
    def __init__(self, snapshot: Mapping[str, str], paths: UserPaths) -> None:
        self.snapshot = dict(snapshot)
        self.paths = paths

    def for_process(
        self,
        *,
        inherit: bool = True,
        overrides: Mapping[str, str] | None = None,
        removals: Iterable[str] = (),
        session_additions: Mapping[str, str] | None = None,
    ) -> dict[str, str]:
        result = self.snapshot.copy() if inherit else {}
        for key in defaults.SESSION_KEYS:
            result.pop(key, None)
        if inherit:
            result.update(
                {
                    "HOME": str(self.paths.home),
                    defaults.XDG_CONFIG_HOME: str(self.paths.config_dir),
                    defaults.XDG_DATA_HOME: str(self.paths.data_dir),
                    defaults.XDG_CACHE_HOME: str(self.paths.cache_dir),
                    defaults.XDG_STATE_HOME: str(self.paths.state_dir),
                }
            )
        for key in removals:
            result.pop(key, None)
        if overrides is not None:
            result.update(overrides)
        if session_additions is not None:
            result.update(session_additions)
        return result


def current_platform() -> PlatformContext:
    snapshot = dict(os.environ)
    home = absolute_path.validate_python(pwd.getpwuid(os.getuid()).pw_dir)
    paths = UserPaths(
        home=home,
        config_dir=_directory(snapshot, defaults.XDG_CONFIG_HOME, home),
        data_dir=_directory(snapshot, defaults.XDG_DATA_HOME, home),
        cache_dir=_directory(snapshot, defaults.XDG_CACHE_HOME, home),
        state_dir=_directory(snapshot, defaults.XDG_STATE_HOME, home),
        uses_xdg=True,
    )
    environment = DebianEnvironment(snapshot, paths)
    package_environment = {
        key: value
        for key, value in environment.for_process().items()
        if key in defaults.PACKAGE_KEYS
    }
    return PlatformContext(paths, environment, package_environment)
