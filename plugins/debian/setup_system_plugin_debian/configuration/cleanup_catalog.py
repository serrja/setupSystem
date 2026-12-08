"""Small catalog of reviewed optional system packages."""

from __future__ import annotations

from types import MappingProxyType

from setup_system_plugin_debian.models.cleanup_candidate import Candidate

CLEANUP_CATALOG = MappingProxyType(
    {
        "nano": Candidate.model_validate(
            {
                "reason": "Keep one primary editor and an independent spare.",
                "requires_verified_editor": True,
            }
        ),
        "vim-tiny": Candidate.model_validate(
            {
                "reason": "Optional minimal editor when a tested replacement and "
                "backup are installed.",
                "requires_verified_editor": True,
            }
        ),
        "reportbug": Candidate.model_validate(
            {"reason": "Optional interactive Debian bug-reporting client."}
        ),
        "popularity-contest": Candidate.model_validate(
            {"reason": "Optional Debian package-usage reporting."}
        ),
        "debian-faq": Candidate.model_validate(
            {"reason": "Optional local Debian FAQ documentation."}
        ),
        "doc-debian": Candidate.model_validate({"reason": "Optional local Debian documentation."}),
    }
)
