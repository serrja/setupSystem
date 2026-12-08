"""Default local executable."""

from __future__ import annotations

from pathlib import Path

EXECUTABLE = Path("/usr/bin/codex")


GITHUB_RELEASE_HOSTS = frozenset(
    {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
)
