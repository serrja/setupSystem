"""Resolve catalog entries and bind activation to the deployment's trust policy."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from pathlib import Path

from packaging.version import Version
from setup_system_sdk.ports.download import DownloadPort

from setup_system.domain.releases import Activation, CatalogEntry, SelectedRelease
from setup_system.infrastructure.plugins.discovery import (
    Release,
    TrustPolicy,
    entry_point_catalog,
    preview_link,
    release_catalog,
)
from setup_system.infrastructure.plugins.environments import install_release
from setup_system.infrastructure.plugins.generation_store import installed
from setup_system.infrastructure.plugins.lifecycle import removable, retire, toggle


@dataclass(frozen=True)
class ReleaseCatalog:
    root: Path
    sources: tuple[Path, ...]
    client: DownloadPort
    policy: TrustPolicy

    def guides(self, release: Activation) -> dict[str, str]:
        return {
            key: (release.resources / f"{key}.md").read_text(encoding="utf-8")
            for key in ("help", "settings_reference")
        }

    def entries(self) -> tuple[CatalogEntry, ...]:
        releases = release_catalog(self.sources)
        available = {e.manifest.id: e for e in releases if e.manifest and e.release}
        release_ids = {e.manifest.id for e in releases if e.manifest}
        packaged = (
            *releases,
            *(
                e
                for e in entry_point_catalog()
                if not e.manifest or e.manifest.id not in release_ids
            ),
        )
        selected = self.installed()
        selected_ids = {e.manifest.id for e in selected if e.manifest}
        visible = []
        for entry in selected:
            candidate = available.get(entry.manifest.id) if entry.manifest else None
            if (
                candidate
                and candidate.release
                and candidate.manifest
                and entry.manifest
                and entry.active_digest
                and not entry.disabled
                and candidate.release.digest != entry.active_digest
                and Version(candidate.manifest.version) >= Version(entry.manifest.version)
            ):
                entry = replace(entry, available_release=candidate.release)
            visible.append(entry)
        return (
            *visible,
            *(e for e in packaged if not e.manifest or e.manifest.id not in selected_ids),
        )

    def installed(self) -> tuple[CatalogEntry, ...]:
        return installed(self.root)

    async def preview(self, url: str) -> Release:
        return await preview_link(url, self.policy, self.client)

    async def install(
        self,
        release: SelectedRelease,
        digest: str,
        validate: Callable[[Activation], Awaitable[None]],
        progress: Callable[[str], Awaitable[None]] | None,
    ) -> Activation:
        return await install_release(
            Release(release.payload, release.origin),
            policy=self.policy.model_copy(update={"digests": self.policy.digests | {digest}}),
            env_root=self.root,
            client=self.client,
            validate_settings=validate,
            progress=progress,
        )

    def enable(self, plugin: str, enabled: bool) -> None:
        toggle(self.root, plugin, enable=enabled)

    def removal_files(self, plugin: str) -> tuple[str, ...]:
        return removable(self.root, plugin)

    def remove(self, plugin: str, files: tuple[str, ...]) -> None:
        retire(self.root, plugin, files)
