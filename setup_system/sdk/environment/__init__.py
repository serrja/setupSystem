"""Environment snapshots and explicit, isolated subprocess instructions."""

from __future__ import annotations

import os
from collections.abc import Iterable, Mapping

from setup_system.sdk.paths import UserPaths

_PATH_KEYS = frozenset(
    {"HOME", "USERPROFILE", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME"}
)
_SESSION_KEYS = frozenset({"XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"})


class EnvironmentService:
    def __init__(self, snapshot: Mapping[str, str], user_paths: UserPaths) -> None:
        self._snapshot = dict(snapshot)
        self._paths = user_paths

    @property
    def user_paths(self) -> UserPaths:
        return self._paths

    @staticmethod
    def snapshot_current() -> dict[str, str]:
        """An explicit snapshot, never emitted to UI/logs by this service."""
        return dict(os.environ)

    def for_process(
        self,
        *,
        inherit: bool = True,
        overrides: Mapping[str, str] | None = None,
        removals: Iterable[str] = (),
        session_additions: Mapping[str, str] | None = None,
    ) -> dict[str, str]:
        """Build an instruction mapping; {} is meaningful and remains {}.

        Session additions must come from a verified platform backend. The portable
        service cannot authenticate a login session. HOME/XDG identity overrides
        are rejected rather than silently mixed with a previously resolved user.
        """
        remove = tuple(removals)
        edits = dict(overrides) if overrides is not None else {}
        sessions = dict(session_additions) if session_additions is not None else {}
        if (_PATH_KEYS | _SESSION_KEYS).intersection((*edits, *remove)):
            raise ValueError("User/session paths must come from the resolved context/backend")
        if set(sessions) - _SESSION_KEYS:
            raise ValueError("Unsupported session addition")
        result = dict(self._snapshot) if inherit else {}
        for key in _SESSION_KEYS:
            result.pop(key, None)
        if inherit:
            result["HOME"] = str(self._paths.home)
            if os.name == "nt":
                result["USERPROFILE"] = str(self._paths.home)
            if self._paths.uses_xdg:
                result.update(
                    {
                        "XDG_CONFIG_HOME": str(self._paths.config_dir),
                        "XDG_DATA_HOME": str(self._paths.data_dir),
                        "XDG_CACHE_HOME": str(self._paths.cache_dir),
                        "XDG_STATE_HOME": str(self._paths.state_dir),
                    }
                )
        for key in remove:
            result.pop(key, None)
        result.update(edits)
        result.update(sessions)
        for key, value in result.items():
            if not key or "=" in key or "\x00" in key or "\x00" in value:
                raise ValueError("Invalid environment entry")
        return result


__all__ = ["EnvironmentService"]
