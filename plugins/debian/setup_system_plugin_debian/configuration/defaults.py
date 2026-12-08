"""Default release asset origins for the Debian backend."""

from __future__ import annotations

GITHUB_RELEASE_HOSTS = frozenset(
    {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}
)
