"""Render a named desktop entry for a packaged application."""

from __future__ import annotations

import re
from pathlib import Path

from setup_system_desktop_theme.models.launcher_fields import LauncherFields as LauncherFields


def launcher_file(
    directory: Path, profile: LauncherFields, plugin: str, executable: str, args: tuple[str, ...]
) -> dict[Path, bytes]:
    if not re.fullmatch(r"[a-z][a-z0-9-]*", plugin) or not re.fullmatch(
        r"/usr/bin/[a-z][a-z0-9-]*", executable
    ):
        raise ValueError("Expected a packaged application and launcher namespace")
    if not all(re.fullmatch(r"(?:-{1,2})?[a-z][a-z0-9-]{0,63}", arg) for arg in args):
        raise ValueError("The application launcher accepts only fixed native argument words")
    path = directory / f"setup-system-{plugin}-{profile.profile_id}.desktop"
    content = (
        "[Desktop Entry]\nType=Application\n"
        f"Name={profile.name}\nTryExec={executable}\n"
        f"Exec={' '.join((executable, *args))}\n"
        f"Icon={Path(executable).name}\nTerminal=false\n"
    )
    return {path: content.encode()}
