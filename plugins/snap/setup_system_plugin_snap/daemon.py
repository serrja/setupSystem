"""Read snapd's structured state and verify Store-issued revision assertions."""

from __future__ import annotations

import base64
import re
import stat
import subprocess
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx

from setup_system.sdk.plugins import CancellationPolicy
from setup_system.sdk.processes import ThreadIO
from setup_system_plugin_snap.configuration.settings import Settings
from setup_system_plugin_snap.models.connections import Connections as Connections
from setup_system_plugin_snap.models.interfaces import Interfaces as Interfaces
from setup_system_plugin_snap.models.local import Local as Local
from setup_system_plugin_snap.models.native import Native as Native
from setup_system_plugin_snap.models.saved import Saved as Saved
from setup_system_plugin_snap.models.slot import Slot as Slot
from setup_system_plugin_snap.models.snapshot_set import SnapshotSet as SnapshotSet
from setup_system_plugin_snap.models.snapshots import Snapshots as Snapshots
from setup_system_plugin_snap.store import Revision, response_bytes
from setup_system_plugin_snap.types.catalog_types import Confinement, PublisherValidation

SOCKET = Path("/run/snapd.socket")


@asynccontextmanager
async def connection() -> AsyncIterator[httpx.AsyncClient]:
    meta = SOCKET.lstat()
    if SOCKET.resolve() != SOCKET or meta.st_uid != 0 or not stat.S_ISSOCK(meta.st_mode):
        raise ValueError("A protected snapd socket is required")
    async with httpx.AsyncClient(
        transport=httpx.AsyncHTTPTransport(uds=str(SOCKET)),
        base_url="http://localhost/v2/",
        timeout=5,
        trust_env=False,
    ) as client:
        yield client


async def snapshot_sets(client: httpx.AsyncClient, item: Revision) -> set[int] | None:
    reply = Snapshots.model_validate_json(
        await response_bytes(client, "snapshots", {"snaps": item.name})
    )
    return {
        group.id
        for group in reply.result
        if any(
            s.snap == item.name and s.snap_id == item.snap_id and s.revision == str(item.revision)
            for s in group.snapshots
        )
    } or None


async def installed(
    client: httpx.AsyncClient, *, all_revisions: bool = False
) -> list[Native] | None:
    query = {"select": "all"} if all_revisions else {}
    return Local.model_validate_json(await response_bytes(client, "snaps", query)).result or None


async def checked_tool(
    io: ThreadIO,
    settings: Settings,
    *args: str,
    timeout: float | None = None,
    transaction: bool = False,
) -> str:
    result = await io.run(
        [str(settings.executable), *args],
        stdin=subprocess.DEVNULL,
        cwd="/",
        env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C", "HOME": "/"},
        timeout=None if transaction else (settings.timeout_seconds if timeout is None else timeout),
        cancellation=CancellationPolicy.SAFE_BOUNDARY
        if transaction
        else CancellationPolicy.TERMINATE,
        max_output_bytes=65536,
    )
    return result.stdout.decode(errors="replace")


async def content(client: httpx.AsyncClient, name: str) -> set[str] | None:
    reply = Interfaces.model_validate_json(
        await response_bytes(
            client, "connections", {"select": "all", "interface": "content", "snap": name}
        )
    )
    return {
        slot.attrs.content
        for slot in reply.result.slots
        if slot.snap == name and slot.interface == "content" and slot.attrs.content
    } or None


async def actual(
    io: ThreadIO,
    settings: Settings,
    item: Native,
    publisher_id: str | None = None,
    publisher_validation: PublisherValidation = "verified",
    confinement: Confinement = "strict",
) -> Revision:
    if item.publisher is None or item.publisher.validation != publisher_validation:
        raise ValueError("The installed publisher validation differs from the catalog")
    if publisher_id is not None and item.publisher.id != publisher_id:
        raise ValueError("The installed publisher differs from the approved identity")
    if (item.status, item.confinement, item.devmode, item.trymode) != (
        "active",
        confinement,
        False,
        False,
    ):
        raise ValueError("An installed snap has different confinement or is inactive")
    if not item.revision.isdecimal() or not re.fullmatch(r"[a-zA-Z0-9]{32}", item.id):
        raise ValueError("A signed installed revision is required")
    signed = await checked_tool(
        io,
        settings,
        "known",
        "snap-revision",
        "snap-id=" + item.id,
        "snap-revision=" + item.revision,
    )
    digests = re.findall(r"^snap-sha3-384: ([A-Za-z0-9_-]{64})$", signed, re.MULTILINE)
    if len(digests) != 1:
        raise ValueError("The local signed assertion is unavailable")
    return Revision(
        name=item.name,
        snap_id=item.id,
        revision=int(item.revision),
        version=item.version,
        sha3=base64.urlsafe_b64decode(digests[0]).hex(),
        confinement=confinement,
    )


async def preserve_data(
    io: ThreadIO, settings: Settings, client: httpx.AsyncClient, item: Revision
) -> None:
    previous = await snapshot_sets(client, item)
    await checked_tool(io, settings, "save", item.name, transaction=True)
    current = await snapshot_sets(client, item)
    if current is None:
        raise ValueError("The completed snap save returned no snapshots")
    new = current if previous is None else current - previous
    if len(new) != 1:
        raise ValueError("The data snapshot could not be identified")
    await checked_tool(
        io, settings, "check-snapshot", str(new.pop()), item.name, timeout=settings.snapshot_timeout
    )
