"""Names of setup-system's Textual commands."""

from __future__ import annotations

from enum import StrEnum


class UIAction(StrEnum):
    ADD_EXTENSION = "add_extension"
    CANCEL_OPERATION = "cancel_operation"
    EXIT_APP = "exit_app"
    CANCEL = "cancel"
    CLOSE = "close"
