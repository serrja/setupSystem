"""Bindings and labels for host UI commands."""

from __future__ import annotations

from textual.binding import Binding, BindingType

from setup_system.enums.ui_action import UIAction

ADD_EXTENSION = "Add extension"
CANCEL_OPERATION = "Cancel operation"
QUIT = "Quit"

APP_BINDINGS: list[BindingType] = [
    Binding("ctrl+a", UIAction.ADD_EXTENSION.value, ADD_EXTENSION),
    Binding("ctrl+x", UIAction.CANCEL_OPERATION.value, CANCEL_OPERATION),
    Binding("ctrl+q", UIAction.EXIT_APP.value, QUIT, priority=True),
]
CANCEL_BINDINGS: list[BindingType] = [Binding("escape", UIAction.CANCEL.value, "Cancel")]
CLOSE_BINDINGS: list[BindingType] = [Binding("escape", UIAction.CLOSE.value, "Close")]
