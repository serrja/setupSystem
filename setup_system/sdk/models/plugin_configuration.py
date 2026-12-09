from __future__ import annotations

from pydantic import Field

from setup_system.sdk._validation import Values
from setup_system.sdk.enums.setting_source import SettingSource
from setup_system.sdk.models.error_report import ErrorReport
from setup_system.sdk.models.field_spec import FieldSpec
from setup_system.sdk.models.inputs import Inputs


class PluginConfiguration(Inputs):
    schema_fields: FieldSpec
    saved: Values = Field(repr=False)
    effective: Values = Field(repr=False)
    environment: frozenset[str]
    sources: dict[str, SettingSource] = Field(default_factory=dict)
    revision: str | None = None
    error: ErrorReport | None = None
