"""A resolved release and the verified archive identities it declares."""

from __future__ import annotations

from setup_system.sdk.errors.catalog import ERROR_RELEASE_ASSET_UNAVAILABLE, SetupError
from setup_system.sdk.models.inputs import Inputs


class ReleaseInfo(Inputs):
    draft: bool
    prerelease: bool
    tag_name: str
    published_at: str
    assets: dict[str, tuple[str, str]]

    def asset(self, name: str) -> tuple[str, str]:
        try:
            return self.assets[name]
        except KeyError:
            raise SetupError(ERROR_RELEASE_ASSET_UNAVAILABLE, name) from None
