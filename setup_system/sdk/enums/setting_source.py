"""Where an effective extension setting came from."""

from __future__ import annotations

from enum import StrEnum


class SettingSource(StrEnum):
    DEFAULT = "default"
    SAVED = "saved"
    ENVIRONMENT = "env"
    OVERRIDE = "override"
