"""Named portable paths used by Linux desktop integrations."""

from __future__ import annotations

from pathlib import Path

from setup_system.sdk.paths import PathService


def user_directories() -> dict[str, Path]:
    paths = PathService().current_user()
    return {
        "config": paths.config_dir,
        "data": paths.data_dir,
        "state": paths.state_dir,
        "cache": paths.cache_dir,
    }
