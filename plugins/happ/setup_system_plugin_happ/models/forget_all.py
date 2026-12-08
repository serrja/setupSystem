from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import Inputs
from setup_system_plugin_happ.types.slug import Slug


class ForgetAll(Inputs):
    subscriptions: list[Slug] = Field(
        min_length=1,
        max_length=32,
        description="Select the exact local subscription IDs to forget.",
        json_schema_extra={"ui": {"widget": "selection_list", "choice_provider": "subscriptions"}},
    )
