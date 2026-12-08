from __future__ import annotations

from pathlib import Path

from pydantic import Field

from setup_system_plugin_git.models.named_identity import NamedIdentity


class RepositoryIdentity(NamedIdentity):
    repository: Path = Field(
        description="Select the root of the Git checkout to inspect or configure.",
        title="Checkout root",
        json_schema_extra={"ui": {"widget": "path"}},
    )
