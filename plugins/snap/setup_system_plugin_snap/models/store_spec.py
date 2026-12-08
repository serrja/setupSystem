from __future__ import annotations

from pydantic import BaseModel, Field, TypeAdapter

from setup_system_plugin_snap.enums.snap_kind import SnapKind
from setup_system_plugin_snap.models.plug import Plug
from setup_system_plugin_snap.types.catalog_types import SnapName


class StoreSpec(BaseModel):
    kind: SnapKind = Field(default=SnapKind.APP, alias="type")
    base: str | None = None
    plugs: dict[str, Plug | None] = Field(default_factory=dict)
    slots: dict[str, Plug | None] = Field(default_factory=dict)

    def requirements(self) -> dict[str, set[str]]:
        required: dict[str, set[str]] = {}
        if self.kind is SnapKind.APP:
            if self.base != "none":
                required[TypeAdapter(SnapName).validate_python(self.base or "core")] = set()
            for name, plug in self.plugs.items():
                if plug and plug.provider:
                    provider = TypeAdapter(SnapName).validate_python(
                        plug.provider.partition(":")[0]
                    )
                    required.setdefault(provider, set()).add(plug.content or name)
        return required

    def content(self) -> set[str]:
        return {
            slot.content or name
            for name, slot in self.slots.items()
            if slot and slot.interface == "content"
        }
