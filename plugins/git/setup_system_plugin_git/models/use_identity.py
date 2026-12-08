from __future__ import annotations

from setup_system_plugin_git.models.repository_identity import RepositoryIdentity


class UseIdentity(RepositoryIdentity):
    """Override identity only inside this exact repository."""
