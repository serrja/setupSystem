"""Read the signed Store release identity and its declared shared dependencies."""

from __future__ import annotations

import asyncio

import httpx
import yaml
from pydantic import TypeAdapter

from setup_system_plugin_snap.configuration.settings import Settings
from setup_system_plugin_snap.enums.snap_kind import SnapKind as SnapKind
from setup_system_plugin_snap.models.channel import Channel as Channel
from setup_system_plugin_snap.models.document import Document as Document
from setup_system_plugin_snap.models.download import Download as Download
from setup_system_plugin_snap.models.entry import Entry as Entry
from setup_system_plugin_snap.models.plug import Plug as Plug
from setup_system_plugin_snap.models.publisher import Publisher as Publisher
from setup_system_plugin_snap.models.revision import Revision as Revision
from setup_system_plugin_snap.models.socket_attributes import SocketAttributes as SocketAttributes
from setup_system_plugin_snap.models.store_identity import StoreIdentity as StoreIdentity
from setup_system_plugin_snap.models.store_spec import StoreSpec as StoreSpec
from setup_system_plugin_snap.types.catalog_types import CatalogIdentity, SnapName


async def response_bytes(
    client: httpx.AsyncClient,
    endpoint: str,
    params: dict[str, str],
    *,
    headers: dict[str, str] | None = None,
    limit: int = 8 * 1024 * 1024,
    timeout: float = 15,
    chunk_size: int = 65536,
) -> bytes:
    async with (
        asyncio.timeout(timeout),
        client.stream("GET", endpoint, params=params, headers=headers) as response,
    ):
        response.raise_for_status()
        data = bytearray()
        async for chunk in response.aiter_bytes(chunk_size):
            if len(data) + len(chunk) > limit:
                raise ValueError("The response exceeded the inspection limit")
            data.extend(chunk)
        return bytes(data)


async def latest(
    client: httpx.AsyncClient,
    settings: Settings,
    name: SnapName,
    arch: str,
    identity: CatalogIdentity | None,
) -> tuple[Revision, StoreSpec]:
    TypeAdapter(SnapName).validate_python(name)
    data = await response_bytes(
        client,
        str(settings.store_url) + name,
        {"fields": "snap-id,name,publisher,version,revision,confinement,download,snap-yaml"},
        headers={"Snap-Device-Series": "16", "Snap-Device-Architecture": arch},
        limit=settings.store_max_bytes,
        timeout=settings.store_timeout,
        chunk_size=settings.store_chunk_bytes,
    )
    document = Document.model_validate_json(data)
    publisher = document.snap.publisher
    expected_validation = identity[2] if identity else "verified"
    expected_confinement = identity[3] if identity else "strict"
    if (
        document.name != name
        or publisher.validation != expected_validation
        or (identity and (document.snap_id, publisher.id) != identity[:2])
    ):
        raise ValueError("The Snap Store publisher or identity differs")
    matches = [
        row
        for row in document.channels
        if row.channel.architecture == arch
        and (row.channel.track, row.channel.risk, row.channel.name)
        == ("latest", "stable", "stable")
    ]
    if len(matches) != 1 or matches[0].confinement != expected_confinement:
        raise ValueError("The Store release has different confinement")
    entry = matches[0]
    return Revision(
        name=name,
        snap_id=document.snap_id,
        revision=entry.revision,
        version=entry.version,
        sha3=entry.download.sha3,
        confinement=entry.confinement,
    ), StoreSpec.model_validate(yaml.safe_load(entry.manifest))
