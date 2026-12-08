"""Semantic error areas shared with extension authors."""

from __future__ import annotations

from enum import StrEnum


class ErrorArea(StrEnum):
    CONFIGURATION = "configuration"
    INPUT_VALIDATION = "input_validation"
    PLUGIN_DISCOVERY = "plugin_discovery"
    PLUGIN_LOAD = "plugin_load"
    PROVIDER_RESOLUTION = "provider_resolution"
    DOWNLOAD = "download"
    PACKAGE_CONNECTION = "package_connection"
    PLUGIN_ACTION = "plugin_action"
    AUTHORIZATION = "authorization"
    PROCESS_EXECUTION = "process_execution"
    SETTINGS_STORAGE = "settings_storage"
    UI = "ui"
    INTERNAL = "internal"
