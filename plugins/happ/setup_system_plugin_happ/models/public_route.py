from __future__ import annotations

from typing import Literal

from pydantic import Field, IPvAnyAddress

from setup_system.sdk.plugins import Inputs


class PublicRoute(Inputs):
    name: str = Field(alias="Name")
    strategy: str = Field(alias="DomainStrategy")
    domestic_type: Literal["DoU"] | None = Field(default=None, alias="DomesticDNSType")
    domestic_ip: IPvAnyAddress | None = Field(default=None, alias="DomesticDNSIP")
    direct_sites: list[str] = Field(default_factory=list, alias="DirectSites", max_length=256)
    proxy_sites: list[str] = Field(default_factory=list, alias="ProxySites", max_length=256)
    block_sites: list[str] = Field(default_factory=list, alias="BlockSites", max_length=256)
    direct_ip: list[str] = Field(default_factory=list, alias="DirectIp", max_length=256)
    proxy_ip: list[str] = Field(default_factory=list, alias="ProxyIp", max_length=256)
    block_ip: list[str] = Field(default_factory=list, alias="BlockIp", max_length=256)
