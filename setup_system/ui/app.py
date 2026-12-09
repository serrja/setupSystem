"""Navigate installed extensions and observe application-owned operations."""

from __future__ import annotations

import asyncio
from collections import deque
from typing import ClassVar
from uuid import UUID

from pydantic import SecretBytes, SecretStr
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import BindingType
from textual.containers import Horizontal, Vertical
from textual.reactive import reactive
from textual.widgets import Button, Footer, Header, Select, Static

from setup_system.diagnostics import Redactor, present_error
from setup_system.enums.ui_action import UIAction
from setup_system.sdk.access import AuthorizationChallenge
from setup_system.sdk.application import ApplicationAPI, OperationStatus, PluginInfo
from setup_system.sdk.models.error_report import ErrorReport
from setup_system.ui.bindings import ADD_EXTENSION, APP_BINDINGS, CANCEL_OPERATION
from setup_system.ui.choice_results import ChoicePolicy
from setup_system.ui.commands import Command
from setup_system.ui.error_dialog import ErrorDialog
from setup_system.ui.plugin_dialogs import Confirm, Prompt, SecretPrompt
from setup_system.ui.plugin_page import PluginPage


class SetupApp(App[None]):
    CSS_PATH = "app.tcss"
    BINDINGS: ClassVar[list[BindingType]] = APP_BINDINGS
    cancel_available = reactive(False)
    connecting = reactive(False)

    def __init__(self, api: ApplicationAPI, *, choices: ChoicePolicy) -> None:
        super().__init__()
        self.api = api
        self.choice_policy = choices
        self.entries: dict[str, PluginInfo] = {}
        self.installing = False
        self.authorization_response: asyncio.Future[SecretStr | None] | None = None
        self.reports: deque[ErrorReport] = deque()
        self.error_open = False
        self.commands = {
            UIAction.ADD_EXTENSION: Command(self.add_extension, self.add_unavailable, "add"),
            UIAction.CANCEL_OPERATION: Command(
                self.cancel_operation, self.cancel_unavailable, "cancel"
            ),
            UIAction.EXIT_APP: Command(self.shutdown, self.exit_unavailable),
        }

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="toolbar"):
            yield Select[str]([], prompt="Installed extensions", id="plugins", disabled=True)
            yield Button(ADD_EXTENSION, id="add")
            yield Button(CANCEL_OPERATION, id="cancel", disabled=True)
        yield Vertical(id="extension")
        yield Static("Loading installed extensions…", id="status", markup=False)
        yield Footer()

    def on_mount(self) -> None:
        self.load_catalog()

    @work(exclusive=True, group="catalog")
    async def load_catalog(self) -> None:
        try:
            rows = await self.api.plugins()
            if not self.is_running:
                return
            select = self.query_one("#plugins", Select)
            current = select.value
            self.entries = {} if rows is None else {row.plugin_id: row for row in rows}
            select.set_options([(row.name, row.plugin_id) for row in self.entries.values()])
            select.disabled = not self.entries
            if isinstance(current, str) and current in self.entries:
                select.value = current
            elif self.entries:
                select.value = next(iter(self.entries))
            self.status("No extensions are installed" if rows is None else "")
        except Exception as error:
            self.failure(error)

    @on(Select.Changed, "#plugins")
    def select_plugin(self, event: Select.Changed) -> None:
        key = event.value
        if isinstance(key, str):
            self.show_plugin(key)

    @work(exclusive=True, group="plugin-page")
    async def show_plugin(self, key: str) -> None:
        try:
            info = self.entries[key]
            target = self.query_one("#extension", Vertical)
            await target.remove_children()
            await target.mount(PluginPage(self.api, info, self.choice_policy))
        except Exception as error:
            self.failure(error)

    @on(PluginPage.ConfigurationSaved)
    def refresh_name(self) -> None:
        self.update_catalog_labels()

    @work(exclusive=True, group="catalog-names")
    async def update_catalog_labels(self) -> None:
        try:
            rows = await self.api.plugins()
            if rows is None or not self.is_running:
                return
            select = self.query_one("#plugins", Select)
            selected = select.value
            self.entries = {row.plugin_id: row for row in rows}
            with self.prevent(Select.Changed):
                select.set_options([(row.name, row.plugin_id) for row in rows])
                if isinstance(selected, str) and selected in self.entries:
                    select.value = selected
        except Exception as error:
            self.failure(error)

    @on(PluginPage.Error)
    def page_error(self, message: PluginPage.Error) -> None:
        self.show_error(message.detail)

    def status(self, text: str) -> None:
        self.query_one("#status", Static).update(text)

    def failure(self, error: Exception) -> None:
        if self.is_running:
            self.show_error(present_error(error, Redactor()))

    @on(PluginPage.Reviewed)
    def start_reviewed_action(self, event: PluginPage.Reviewed) -> None:
        try:
            operation = self.api.start(event.preview, self.authorize)
        except Exception as error:
            self.failure(error)
            return
        self.status(f"Running {event.preview.request.action_id} for {operation.plugin_id}")
        self.cancel_available = operation.can_cancel
        self.observe(operation.id)

    async def authorize(self, challenge: AuthorizationChallenge) -> SecretBytes | None:
        response: asyncio.Future[SecretStr | None] = asyncio.get_running_loop().create_future()
        self.authorization_response = response
        dialog = SecretPrompt(challenge.prompt)

        def answered(value: SecretStr | None) -> None:
            if not response.done():
                response.set_result(value)

        self.push_screen(dialog, callback=answered)
        try:
            secret = await response
            return None if secret is None else SecretBytes(secret.get_secret_value().encode())
        finally:
            self.authorization_response = None
            if self.is_running and dialog.is_active:
                dialog.action_cancel()

    @work(group="operation")
    async def observe(self, operation_id: UUID) -> None:
        try:
            result = await self.api.result(operation_id)
            if result.failure is not None:
                self.show_error(result.failure)
            self.status(
                Redactor().clean(
                    f"{result.outcome.value.replace('_', ' ').capitalize()} · {result.message}"
                )
            )
        except Exception as error:
            self.status("Action failed. Review current state for partial changes.")
            self.failure(error)
        finally:
            self.cancel_available = False

    def show_error(self, report: ErrorReport) -> None:
        self.reports.append(report)
        if not self.error_open:
            self.open_error()

    def open_error(self) -> None:
        self.error_open = True
        self.push_screen(ErrorDialog(self.reports.popleft()), callback=self.error_closed)

    def error_closed(self, result: None) -> None:
        self.error_open = False
        if self.reports and self.is_running:
            self.call_later(self.open_error)

    def watch_cancel_available(self) -> None:
        self.refresh_commands()

    def watch_connecting(self) -> None:
        self.refresh_commands()

    def refresh_commands(self) -> None:
        for command in self.commands.values():
            if command.button is not None:
                for button in self.query(f"#{command.button}").results(Button):
                    button.disabled = not command.available()
                    button.tooltip = command.why_disabled()
        self.refresh_bindings()

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        try:
            command = self.commands.get(UIAction(action))
        except ValueError:
            command = None
        if command is None:
            return super().check_action(action, parameters)
        return True if command.available() else None

    def add_unavailable(self) -> str | None:
        return "An extension connection is active" if self.connecting else None

    def cancel_unavailable(self) -> str | None:
        return None if self.cancel_available else "No cancellable operation"

    def exit_unavailable(self) -> str | None:
        operation = self.api.active_operation()
        if self.installing or (
            operation is not None
            and operation.status is OperationStatus.RUNNING
            and not operation.can_cancel
        ):
            return "Wait for the current operation or cancel its authorization prompt"
        return None

    @on(Button.Pressed, "#cancel")
    def action_cancel_operation(self) -> None:
        self.commands[UIAction.CANCEL_OPERATION].invoke()

    def cancel_operation(self) -> None:
        operation = self.api.active_operation()
        if operation is not None and self.api.cancel(operation.id):
            self.status("Cancelling the current action…")

    def action_exit_app(self) -> None:
        self.commands[UIAction.EXIT_APP].invoke()

    @work(exclusive=True, group="shutdown")
    async def shutdown(self) -> None:
        try:
            await self.api.close()
        except Exception as error:
            self.failure(error)
            return
        self.close_interface()

    def close_interface(self) -> None:
        pending = self.authorization_response
        if pending is not None and not pending.done():
            pending.set_result(None)
        self.exit()

    @on(Button.Pressed, "#add")
    def action_add_extension(self) -> None:
        self.commands[UIAction.ADD_EXTENSION].invoke()

    @work(group="add")
    async def add_extension(self) -> None:
        if self.connecting:
            return
        self.connecting = True
        try:
            source = await self.push_screen_wait(Prompt("HTTPS URL to a plugin wheel"))
            if not source:
                return
            digest = await self.push_screen_wait(Prompt("Expected SHA-256, if available"))
            if digest is None:
                return
            self.status("Downloading wheel…")
            artifact = await self.api.download(source.strip(), digest.strip() or None)
            self.status(f"Downloaded {artifact.filename}")
            approved = await self.push_screen_wait(
                Confirm(
                    f"Connect trusted Python code?\n\n{artifact.filename}\n"
                    f"SHA-256 {artifact.sha256}\n{artifact.size_bytes} bytes",
                    "Connect wheel",
                )
            )
            if approved:
                self.installing = True
                self.status("Connecting wheel and checking dependencies…")
                await self.api.connect(artifact.id)
                self.status("Wheel connected. Restart setup-system to load it.")
        except Exception as error:
            self.status("Extension connection stopped")
            self.failure(error)
        finally:
            self.installing = False
            self.connecting = False
