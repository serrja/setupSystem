"""Manage ChatGPT through its supported Debian package and native interface."""

from __future__ import annotations

from enum import StrEnum
from typing import ClassVar

from setup_system.sdk.plugins import ActionServices
from setup_system_plugin_chatgpt.configuration.defaults import EXECUTABLE
from setup_system_plugin_chatgpt.enums import PluginAction


class PluginActions(ActionServices):
    executable = str(EXECUTABLE)

    manual: ClassVar[dict[StrEnum, str]] = {
        PluginAction.ACCOUNT: "Sign in from the official ChatGPT account dialog.",
        PluginAction.SETTINGS: "Open ChatGPT Settings for personalization and account preferences.",
    }
