"""Run a declared profile conversion and verify its revision-checked publication."""

from dataclasses import dataclass

from setup_system_sdk.contracts.transport import UpgradeSettingsRequest, ValidateRequest

from setup_system.application.ports.plugins import ProfileStore, WorkerClient
from setup_system.domain.releases import Activation
from setup_system.domain.settings import SavedValues


@dataclass(frozen=True)
class ProfileUpgrade:
    previous: SavedValues
    current: SavedValues

    @classmethod
    async def prepare(
        cls, release: Activation, store: ProfileStore, workers: WorkerClient
    ) -> "ProfileUpgrade":
        plugin = release.manifest.id
        saved = await store.read(plugin)
        version = release.manifest.settings_version
        values = saved.values
        if saved.version != version and not saved.revision.endswith(":absent"):
            result = await workers.call(
                release,
                UpgradeSettingsRequest(
                    plugin_id=plugin, saved=values, source_version=saved.version
                ),
            )
            values = result.settings
        await workers.call(release, ValidateRequest(plugin_id=plugin, saved=values))
        return cls(saved, SavedValues(values, saved.revision, version))

    async def publish(self, plugin: str, store: ProfileStore) -> SavedValues:
        if self.current == self.previous or self.previous.revision.endswith(":absent"):
            result = self.previous
        else:
            # The store backs up and verifies the displaced file.
            result = await store.write(
                plugin, self.current.values, self.current.version, self.previous.revision
            )
        observed = await store.read(plugin)
        if observed != result:
            raise ValueError(
                f"The published settings for {plugin} differ from the converted profile"
            )
        return observed
