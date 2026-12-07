"""Navigate installed extensions and observe application-owned operations."""

from __future__ import annotations

import asyncio
from typing import ClassVar
from uuid import UUID

from pydantic import SecretBytes, SecretStr
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, Vertical
from textual.reactive import reactive
from textual.widgets import Button, Footer, Header, Select, Static

from setup_system.sdk.access import AuthorizationChallenge
from setup_system.sdk.application import ApplicationAPI, OperationStatus, PluginInfo
from setup_system.sdk.diagnostics import Redactor, present_error
from setup_system.ui.error_panel import ErrorPanel
from setup_system.ui.plugin_dialogs import Confirm, Prompt, SecretPrompt
from setup_system.ui.plugin_page import PluginPage


class SetupApp(App[None]):
    CSS_PATH = "app.tcss"
    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("ctrl+a", "add_extension", "Add extension"),
        Binding("ctrl+x", "cancel_operation", "Cancel operation"),
        Binding("ctrl+q", "exit_app", "Quit", priority=True),
    ]
    cancel_available = reactive(False)
    connecting = reactive(False)

    def __init__(self, api: ApplicationAPI) -> None:
        super().__init__()
        self.api = api
        self.entries: dict[str, PluginInfo] = {}
        self.installing = False

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal(id="toolbar"):
            yield Select[str]([], prompt="Installed extensions", id="plugins", disabled=True)
            yield Button("Add extension", id="add")
            yield Button("Cancel operation", id="cancel", disabled=True)
        yield Vertical(id="extension")
        yield Static("Loading installed extensions…", id="status", markup=False)
        yield ErrorPanel()
        yield Footer()

    def on_mount(self) -> None:
        self.query_one(ErrorPanel).display = False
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
            await target.mount(PluginPage(self.api, info))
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
        self.query_one(ErrorPanel).show(message.detail)

    def status(self, text: str) -> None:
        self.query_one("#status", Static).update(text)

    def failure(self, error: Exception) -> None:
        if self.is_running:
            self.query_one(ErrorPanel).show(present_error(error, Redactor()))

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
        dialog = SecretPrompt(challenge.prompt)

        def answered(value: SecretStr | None) -> None:
            if not response.done():
                response.set_result(value)

        self.push_screen(dialog, callback=answered)
        try:
            secret = await response
            return None if secret is None else SecretBytes(secret.get_secret_value().encode())
        finally:
            if dialog.is_active:
                dialog.action_cancel()

    @work(group="operation")
    async def observe(self, operation_id: UUID) -> None:
        try:
            result = await self.api.result(operation_id)
            if result.failure is not None:
                self.query_one(ErrorPanel).show(result.failure)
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

    def watch_cancel_available(self, enabled: bool) -> None:
        for button in self.query("#cancel").results(Button):
            button.disabled = not enabled
        self.refresh_bindings()

    def watch_connecting(self, connecting: bool) -> None:
        for button in self.query("#add").results(Button):
            button.disabled = connecting
        self.refresh_bindings()

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if action == "cancel_operation":
            return self.cancel_available
        if action == "add_extension":
            return not self.connecting
        return True

    @on(Button.Pressed, "#cancel")
    def action_cancel_operation(self) -> None:
        operation = self.api.active_operation()
        if operation is not None and self.api.cancel(operation.id):
            self.status("Cancelling the current action…")

    def action_exit_app(self) -> None:
        operation = self.api.active_operation()
        if self.installing or (
            operation is not None
            and operation.status is OperationStatus.RUNNING
            and not operation.can_cancel
        ):
            self.notify("Wait for the current operation or cancel its authorization prompt")
            return
        self.exit()

    @on(Button.Pressed, "#add")
    @work(group="add")
    async def action_add_extension(self) -> None:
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
