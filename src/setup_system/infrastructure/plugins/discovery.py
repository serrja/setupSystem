"""Discover plugin metadata and activate reviewed wheels in private uv environments."""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from dataclasses import dataclass, replace
from importlib.metadata import distributions
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal
from urllib.parse import unquote, urljoin, urlsplit

from packaging.specifiers import SpecifierSet
from packaging.utils import parse_wheel_filename
from packaging.version import Version
from pydantic import BaseModel, ConfigDict, Field, JsonValue
from setup_system_sdk import PLUGIN_GROUP
from setup_system_sdk.adapters.blocking import run_sync
from setup_system_sdk.adapters.downloads import download_session
from setup_system_sdk.contracts.common import Identifier, Inputs
from setup_system_sdk.contracts.enums.errors import ErrorCode
from setup_system_sdk.contracts.failures import OperationError
from setup_system_sdk.contracts.manifests import Manifest
from setup_system_sdk.operations.files.generations import bounded_file as _local_file
from setup_system_sdk.ports.download import DownloadPolicy, DownloadPort, validate_https_url
from setup_system_sdk.version import SDK_VERSION

from setup_system.domain.releases import CatalogEntry, ReleaseRecord, Wheel
from setup_system.errors import normalize_failure
from setup_system.infrastructure.plugins.activation_errors import ActivationStage, activation_error
from setup_system.infrastructure.plugins.runtime_target import RuntimeTarget

RELEASE_BYTES = 4 * 1024 * 1024
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class TrustPolicy(Inputs):
    """Set administrator-approved HTTPS origins and independently verified release digests."""

    hosts: frozenset[str] = frozenset()
    digests: frozenset[Digest] = frozenset()


@dataclass(frozen=True)
class Release:
    """Keep immutable preview bytes and bind consent to their SHA-256 digest."""

    payload: bytes
    origin: str | Path

    @property
    def digest(self) -> str:
        return _digest(self.payload)

    def selected(self, target: RuntimeTarget | None = None) -> ReleaseRecord:
        target = target or RuntimeTarget.selected()
        envelope = _Envelope.model_validate_json(self.payload)
        records = []
        identities = set()
        seen = set()
        incompatible_sdks = set()
        supported_sdk = False
        for raw in envelope.releases:
            identity = _ReleaseIdentity.model_validate(raw).manifest
            identities.add(identity.id)
            if Version(SDK_VERSION) not in SpecifierSet(identity.sdk):
                incompatible_sdks.add(identity.sdk)
                continue
            supported_sdk = True
            record = ReleaseRecord.model_validate(raw)
            if not all(parse_wheel_filename(w.name)[3] & target.tags for w in record.wheels):
                continue
            version = Version(record.manifest.version)
            if version in seen:
                raise ValueError(f"Ambiguous compatible releases for {identity.id} {version}")
            seen.add(version)
            records.append(record)
        if len(identities) != 1:
            raise ValueError("Release descriptor names more than one plugin")
        if not records:
            if not supported_sdk:
                raise activation_error(
                    ErrorCode.INCOMPATIBLE_PLUGIN,
                    ActivationStage.DESCRIPTOR,
                    f"Release requires SDK {', '.join(sorted(incompatible_sdks))}. "
                    f"Available SDK: {SDK_VERSION}.",
                )
            raise activation_error(
                ErrorCode.INCOMPATIBLE_WHEEL,
                ActivationStage.DESCRIPTOR,
                f"No compatible wheel set for {target.description}.",
            )
        return max(records, key=lambda item: Version(item.manifest.version))

    @property
    def manifest(self) -> Manifest:
        return self.selected().manifest


class _ManifestId(BaseModel):
    id: Identifier
    sdk: str


class _ReleaseIdentity(BaseModel):
    manifest: _ManifestId


class _Envelope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    format: Literal[1]
    releases: list[dict[str, JsonValue]] = Field(min_length=1, max_length=128)


def wheel_location(wheel: Wheel, origin: str | Path, policy: TrustPolicy) -> str | Path:
    reference = wheel.url or wheel.name
    if isinstance(origin, Path):
        relative = PurePosixPath(reference)
        if relative.is_absolute() or relative.name != wheel.name or ".." in relative.parts:
            raise ValueError(f"Expected a bundle-relative path to {wheel.name}")
        directory = origin.parent
        target = directory / relative
        if target.parent.resolve() != directory.resolve() / relative.parent:
            raise ValueError(f"Bundle directory changed while resolving {wheel.name}")
        return target
    url = urljoin(origin, reference)
    validate_https_url(url, policy.hosts)
    return url


async def fetch(
    url: str, policy: TrustPolicy, limit: int, client: DownloadPort | None = None
) -> bytes:
    bounds = DownloadPolicy(policy.hosts, limit, 15, 60)
    if client is not None:
        return await client.read(url, bounds)
    async with download_session(limit) as session:
        return await session.read(url, bounds)


def reject_single_wheel(name: str) -> None:
    if name.lower().endswith(".whl"):
        raise activation_error(
            ErrorCode.INVALID_REQUEST,
            ActivationStage.DESCRIPTOR,
            "Select a JSON release descriptor with pinned wheels and SHA-256 hashes for its "
            "complete dependency closure. A single wheel cannot be activated.",
        )


def local_release(document: Path) -> Release:
    reject_single_wheel(document.name)
    release = Release(_local_file(document, RELEASE_BYTES), document)
    for wheel in release.selected().wheels:
        wheel_location(wheel, document, TrustPolicy())
    return release


async def preview_link(
    url: str, policy: TrustPolicy, client: DownloadPort | None = None
) -> Release:
    """Resolve an absolute local or HTTPS descriptor without importing plugin code."""
    if Path(url).is_absolute():
        return await run_sync(local_release, Path(url))
    reject_single_wheel(PurePosixPath(unquote(urlsplit(url).path)).name)
    data = await fetch(url, policy, RELEASE_BYTES, client)
    release = Release(data, url)
    for wheel in (await run_sync(release.selected)).wheels:
        wheel_location(wheel, url, policy)
    return release


def release_catalog(paths: tuple[Path, ...]) -> tuple[CatalogEntry, ...]:
    """Inspect explicitly configured release descriptors without loading code."""
    entries = []
    for directory in paths:
        if not directory.is_absolute():
            raise ValueError("Catalog directories must be absolute")
        for document in sorted(directory.glob("*.json")):
            try:
                release = Release(_local_file(document, RELEASE_BYTES), document)
                selected = release.selected()
                if document.stem != selected.manifest.id:
                    raise ValueError("Release filename differs from the declared plugin")
                entries.append(CatalogEntry(selected.manifest, source=document, release=release))
            except (OSError, ValueError, OperationError) as exc:
                detail = normalize_failure(exc, stage=ActivationStage.DESCRIPTOR)
                entries.append(CatalogEntry(None, detail.message, source=document, failure=detail))
    counts = Counter(e.manifest.id for e in entries if e.manifest)
    return tuple(
        replace(e, reason="Duplicate plugin release", release=None)
        if e.manifest and counts[e.manifest.id] > 1
        else e
        for e in entries
    )


def entry_point_catalog() -> tuple[CatalogEntry, ...]:
    """Discover installed manifests without importing the advertised implementation."""
    catalog = []
    for dist in distributions():
        for entry in dist.entry_points:
            if entry.group != PLUGIN_GROUP:
                continue
            try:
                module = entry.module.partition(".")[0]
                if not re.fullmatch(r"[a-z][a-z0-9_]*", module):
                    raise ValueError("Invalid distribution module")
                path = Path(str(dist.locate_file(f"{module}/manifest.json")))
                manifest = Manifest.model_validate_json(_local_file(path, RELEASE_BYTES))
                if (entry.name, entry.value, dist.version) != (
                    manifest.id,
                    manifest.entry_point,
                    manifest.version,
                ):
                    raise ValueError("Distribution metadata differs from manifest")
                catalog.append(CatalogEntry(manifest, source=path))
            except (ValueError, OSError) as exc:
                detail = normalize_failure(exc, stage=ActivationStage.DESCRIPTOR)
                catalog.append(CatalogEntry(None, detail.message, failure=detail))
    counts = Counter(row.manifest.id for row in catalog if row.manifest)
    return tuple(
        replace(row, reason="Duplicate plugin identity")
        if row.manifest and counts[row.manifest.id] > 1
        else row
        for row in catalog
    )
