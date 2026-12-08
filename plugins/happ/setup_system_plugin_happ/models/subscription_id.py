from __future__ import annotations

from pydantic import Field

from setup_system.sdk.plugins import Inputs
from setup_system_plugin_happ.types.slug import Slug


class SubscriptionID(Inputs):
    subscription: Slug = Field(
        description="Identify the local subscription whose settings or routes this action uses.",
        title="Subscription ID",
        json_schema_extra={"ui": {"choice_provider": "subscriptions"}},
    )
