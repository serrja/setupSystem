from __future__ import annotations

from typing import Literal

from pydantic import Field, IPvAnyAddress, IPvAnyNetwork

from setup_system_plugin_happ.models.subscription_id import SubscriptionID
from setup_system_plugin_happ.types.domain import Domain
from setup_system_plugin_happ.types.slug import Slug


class Route(SubscriptionID):
    route_name: Slug = Field(
        description="Name the routing configuration to export for the selected subscription.",
        default="user-route",
        title="User Route name",
    )
    disposition: Literal["direct", "proxy", "block"] = Field(
        description="Route matching traffic directly, through the proxy or to the block list.",
        default="direct",
        title="Rule action",
    )
    domain: Domain | None = Field(
        description="Match this exact DNS name when applying the routing rule.",
        default=None,
        title="Exact DNS name",
    )
    network: IPvAnyNetwork | None = Field(
        description="Match addresses within this IP network when applying the routing rule.",
        default=None,
        title="IPv4 or IPv6 network",
    )
    position: Literal["last", "first"] = Field(
        description="Place this rule at the beginning or end of its routing list.",
        default="last",
        title="Position in this rule list",
    )
    domestic_dns: IPvAnyAddress | None = Field(
        default=None,
        title="Domestic UDP DNS address",
        description="Leave blank to retain the route's current DNS settings.",
    )
    strategy: Literal["AsIs", "IPIfNonMatch"] = Field(
        description="Choose how Happ resolves domain names while matching this route.",
        default="IPIfNonMatch",
        title="Domain strategy",
    )
