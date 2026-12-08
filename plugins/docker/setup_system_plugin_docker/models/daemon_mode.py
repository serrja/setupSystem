from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import Inputs
from setup_system_plugin_docker.types.context_name import CONTEXT_NAME


class DaemonMode(Inputs):
    context: str | None = Field(
        default=None,
        pattern=CONTEXT_NAME,
        title="Existing local Docker context",
        description="Use the rootless or default context when unselected.",
        json_schema_extra={"ui": {"choice_provider": "mode_contexts"}},
    )
