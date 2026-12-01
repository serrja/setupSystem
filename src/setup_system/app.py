"""Textual shell for the plugin catalog and confirmed operations."""

from typing import ClassVar
from uuid import UUID

from pydantic import SecretBytes
from setup_system_sdk.contracts.enums.operation import Outcome
from textual import on, work
from textual.app import ComposeResult
from textual.binding import BindingType
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Footer, Header, Input, OptionList, Static
from textual.widgets.option_list import Option

from setup_system.application.authorization import AuthorizationRequest
from setup_system.application.recovery import OperationHistoryItem, RecoveryAction
from setup_system.bootstrap import Runtime
from setup_system.domain.confirmation import Approval
from setup_system.domain.releases import CatalogEntry
from setup_system.errors import normalize_failure, with_journal_error
from setup_system.ui.error_boundary import SafeApp
from setup_system.ui.error_presenter import ErrorPanel
from setup_system.ui.plugin_dialogs import Confirm, Prompt, SecretPrompt
from setup_system.ui.plugin_page import PluginPage


def history_line(row: OperationHistoryItem) -> str:
    return " · ".join(
        value
        for value in (
            row.operation_id,
            row.plugin_id,
            row.action_id,
            row.phase.value,
            row.outcome.value if row.outcome else "",
            row.started.isoformat(sep=" ", timespec="seconds") if row.started else "",
        )
        if value
    )


class SetupApp(SafeApp[None]):
    TITLE = "setupSystem"
    BINDINGS: ClassVar[list[BindingType]] = [
        ("ctrl+f", "search", "Find plugin"),
        ("ctrl+h", "history", "History"),
        ("ctrl+q", "quit", "Quit"),
    ]
    CSS = """
    #sidebar { width: 32; border-right: solid $accent; padding: 0 1; }
    #workspace, #catalog { height: 1fr; }
    PluginPage, .forms { height: auto; }
    .dialog { width: 75%; height: auto; max-height: 85%; padding: 1 2;
              border: solid $accent; background: $panel; }
    .review-text { height: auto; max-height: 25; }
    Confirm, Prompt, SecretPrompt { align: center middle; }
    """

    def __init__(self, runtime: Runtime) -> None:
        super().__init__()
        self.services = runtime
        self.entries: dict[str, CatalogEntry] = {}

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal():
            with Vertical(id="sidebar"):
                yield Input(placeholder="Search plugins", id="search")
                yield OptionList(id="catalog")
                yield Button("Add from link", id="add")
                yield Button("History", id="history")
                yield Button("Restore files", id="restore-files")
                yield Button("Recover operation", id="recover")
            with Vertical(id="workspace"):
                yield Static("Select a plugin or activate a reviewed release.")
        yield ErrorPanel(id="feedback")
        yield Footer()

    async def on_mount(self) -> None:
        await self.reload_catalog()
        await self.refresh_recovery()

    async def refresh_recovery(self) -> None:
        rollback = await self.services.recovery.available(RecoveryAction.ROLLBACK)
        resume = await self.services.recovery.available(RecoveryAction.RESUME)
        self.query_one("#restore-files", Button).display = bool(rollback)
        self.query_one("#recover", Button).display = bool(resume)

    async def _show_failure(self, failure: Exception, *, stage: str) -> None:
        detail = normalize_failure(failure, stage=stage)
        self.query_one("#feedback", ErrorPanel).set_error(detail)
        try:
            await self.services.journal.emit_failure(detail, failure, stage=stage)
        except Exception as storage_error:
            self.query_one("#feedback", ErrorPanel).set_error(
                with_journal_error(detail, storage_error)
            )

    async def reload_catalog(self, plugin: str | None = None) -> CatalogEntry | None:
        rows = await self.services.plugins.catalog()
        self.entries = {row.manifest.id: row for row in rows if row.manifest}
        self.filter_catalog()
        feedback = self.query_one("#feedback", ErrorPanel)
        failures = [row.failure for row in rows if row.failure]
        if failures:
            feedback.set_errors(failures)
        else:
            feedback.update("\n".join(row.reason for row in rows if row.reason))
        return self.entries.get(plugin) if plugin is not None else None

    @on(Input.Changed, "#search")
    def filter_catalog(self) -> None:
        needle = self.query_one("#search", Input).value.casefold()
        listing = self.query_one("#catalog", OptionList)
        listing.clear_options()
        for key, entry in sorted(self.entries.items()):
            manifest = entry.manifest
            if manifest and needle in (manifest.name + key).casefold():
                listing.add_option(
                    Option(
                        f"{manifest.name} · {key}"
                        + (" · disabled" if entry.disabled else "")
                        + (" · update available" if entry.available_release else ""),
                        id=key,
                        disabled=False,
                    )
                )

    @on(OptionList.OptionSelected, "#catalog")
    async def open_plugin(self, event: OptionList.OptionSelected) -> None:
        key = event.option.id
        if not key or key not in self.entries:
            return
        workspace = self.query_one("#workspace", Vertical)
        await workspace.remove_children()
        await workspace.mount(PluginPage(self.services, self.entries[key], self.reload_catalog))

    def action_search(self) -> None:
        self.query_one("#search", Input).focus()

    @on(Button.Pressed, "#history")
    @work(exit_on_error=False)
    async def action_history(self) -> None:
        self.query_one("#feedback", ErrorPanel).clear_error()
        try:
            rows = await self.services.recovery.history()
            await self.push_screen_wait(
                Confirm(
                    "\n".join(history_line(row) for row in rows) or "No recorded operations.",
                    "Close",
                )
            )
        except Exception as failure:
            await self._show_failure(failure, stage="history")

    @on(Button.Pressed, "#restore-files")
    @work(exit_on_error=False)
    async def restore_files(self) -> None:
        self.query_one("#feedback", ErrorPanel).clear_error()
        try:
            rows = await self.services.recovery.available(RecoveryAction.ROLLBACK)
            if not rows:
                self.query_one("#feedback", ErrorPanel).update(
                    "No file operations are available for rollback."
                )
                return
            value = await self.push_screen_wait(
                Prompt(
                    "Select a completed file operation\n" + "\n".join(history_line(r) for r in rows)
                )
            )
            if not value or value not in {r.operation_id for r in rows}:
                return
            plan = await self.services.recovery.rollback(UUID(value))
            approval = Approval.capture(plan)
            detail = "\n".join([plan.plan.summary, *(r.description() for r in plan.plan.resources)])
            if await self.push_screen_wait(Confirm(detail, "Restore approved files")):
                result = await self.services.operations.apply(approval)
                self.query_one("#feedback", ErrorPanel).show_result(result)
        except Exception as failure:
            await self._show_failure(failure, stage="rollback")

    @on(Button.Pressed, "#recover")
    @work(exit_on_error=False)
    async def recover(self) -> None:
        self.query_one("#feedback", ErrorPanel).clear_error()
        try:
            await self.review_recovery()
        except Exception as failure:
            await self._show_failure(failure, stage="recovery")

    async def review_recovery(self) -> None:
        resumable = await self.services.recovery.available(RecoveryAction.RESUME)
        rows = resumable
        if not rows:
            self.query_one("#feedback", ErrorPanel).update("No unfinished operations.")
            return
        value = await self.push_screen_wait(
            Prompt("Operation to inspect\n" + "\n".join(history_line(r) for r in rows))
        )
        if value and value in {r.operation_id for r in resumable}:
            result = await self.services.recovery.inspect(UUID(value))
            self.query_one("#feedback", ErrorPanel).show_result(result)
            if result.outcome != Outcome.NEEDS_USER_ACTION:
                return
            resume = await self.services.recovery.plan(UUID(value))
            approval = Approval.capture(resume.snapshot)
            lines = ["Verify and finish operation " + value]
            for step in resume.snapshot.plan.steps:
                if step.step_key in resume.remaining:
                    lines.extend(
                        [
                            step.step_key
                            + " · "
                            + step.executor.plugin_id
                            + " · "
                            + step.executor.release_digest,
                            *(row.description() for row in step.resources),
                        ]
                    )
            if await self.push_screen_wait(Confirm("\n".join(lines), "Confirm recovery")):

                async def authorize(request: AuthorizationRequest) -> SecretBytes | None:
                    prompt = SecretPrompt(
                        f"Authorize {request.executor.plugin_id} for {request.operation_id}"
                    )
                    response = await prompt.ask(self)
                    return SecretBytes(response.get_secret_value().encode()) if response else None

                resumed = await self.services.recovery.apply(resume, approval, authorize)
                self.query_one("#feedback", ErrorPanel).show_result(resumed)

    @on(Button.Pressed, "#add")
    @work(exit_on_error=False)
    async def add(self) -> None:
        self.query_one("#feedback", ErrorPanel).clear_error()
        try:
            link = await self.push_screen_wait(
                Prompt("HTTPS release URL or absolute path to a release manifest")
            )
            if not link:
                return
            release = await self.services.plugins.preview_release(link)
            record = release.selected()
            info = [
                f"{record.manifest.name} {record.manifest.version}",
                record.manifest.author,
                record.manifest.source,
                ", ".join(record.manifest.permissions),
                release.digest,
                *(f"{w.name} · {w.sha256}" for w in record.wheels),
            ]
            if not await self.push_screen_wait(Confirm("\n".join(info), "Review activation")):
                return
            digest = await self.push_screen_wait(
                Prompt("Independently verified SHA-256 of this release (blank: latest available)")
            )
            if digest is not None:
                feedback = self.query_one("#feedback", ErrorPanel)

                async def progress(message: str) -> None:
                    feedback.update(message)

                state = await self.services.plugins.activate(
                    release,
                    digest or release.digest,
                    progress,
                )
                await self.reload_catalog()
                feedback.update(f"{state.manifest.name} {state.manifest.version} is active.")
        except Exception as failure:
            await self._show_failure(failure, stage="activation")
