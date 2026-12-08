from __future__ import annotations

from setup_system_plugin_cleanup.models.candidates import Candidates


class PurgeCandidates(Candidates):
    """Require absence of package configuration during purge readback."""
