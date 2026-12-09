"""Settings and action forms for the selected extension."""

from __future__ import annotations

from functools import partial

from textual import on, work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.reactive import reactive
from textual.widgets import Button, Select, Static

from setup_system.diagnostics import Redactor, present_error, secret_values
from setup_system.sdk.application import (
    ActionRequest,
    ApplicationAPI,
    PluginConfiguration,
    PluginInfo,
    Preview,
)
from setup_system.sdk.models.error_report import ErrorReport
from setup_system.sdk.models.field_spec import FieldSpec
from setup_system.sdk.plugins import ActionMode, Outcome, Values
from setup_system.ui.choice_results import ChoicePolicy
from setup_system.ui.form_fields import ValueEditor
from setup_system.ui.help import Help
from setup_system.ui.plugin_dialogs import Confirm, Notice
from setup_system.ui.schema_fields import SchemaForm


class PluginPage(VerticalScroll):
    class Reviewed(Message):
        def __init__(self, preview: Preview) -> None:
            super().__init__()
            self.preview = preview

    class ConfigurationSaved(Message):
        pass

    class Error(Message):
        def __init__(self, detail: ErrorReport) -> None:
            super().__init__()
            self.detail = detail

    ready = reactive(False)
    dirty = reactive(False)
    busy = reactive(False)

    def __init__(self, api: ApplicationAPI, info: PluginInfo, choices: ChoicePolicy) -> None:
        super().__init__()
        self.api = api
        self.choice_policy = choices
        self.info = info
        self.configuration: PluginConfiguration | None = None
        self.action_id: str | None = None
        self.drafts: dict[str, Values] = {}

    def compose(self) -> ComposeResult:
        yield Static(f"{self.info.name} {self.info.version}", markup=False)
        yield Static("Loading configuration…", id="plugin-status", markup=False)
        yield Static("", id="effective-environment", markup=False)
        with Horizontal(classes="form-buttons"):
            yield Button("Help", id="plugin-help")
            if self.info.inspect_available:
                yield Button("Inspect", id="inspect", disabled=True)
            yield Button("Save settings", id="save", disabled=True)
            yield Button("Reset settings", id="reset")
        yield Vertical(id="settings-form")
        if self.info.actions is not None:
            yield Select(
                [(row.label, row.id) for row in self.info.actions],
                id="action",
                prompt="Choose an action",
            )
            yield Vertical(id="input-form")
            yield Button("Preview", id="preview", disabled=True)

    def on_mount(self) -> None:
        self.load()

    @on(ValueEditor.Failed)
    def editor_failed(self, event: ValueEditor.Failed) -> None:
        event.stop()
        self.post_message(self.Error(event.report))

    def _error(self, error: Exception) -> None:
        if self.is_attached:
            view = present_error(error, Redactor())
            for form in self.query(SchemaForm).results(SchemaForm):
                for path, message in view.fields:
                    form.show_error(path, message)
            self.post_message(self.Error(view))

    @work(exclusive=True, group="configuration")
    async def load(self, *, saved: PluginConfiguration | None = None) -> None:
        try:
            profile = await self.api.configuration(self.info.plugin_id) if saved is None else saved
            if not self.is_attached:
                return
            self.configuration = profile
            if profile.error:
                self.post_message(self.Error(profile.error))
            status = (
                "Enabled" if profile.effective.get("enabled") is True else "Actions unavailable"
            )
            if profile.environment:
                status += " · Environment overrides " + ", ".join(sorted(profile.environment))
            self.query_one("#plugin-status", Static).update(status)
            self.query_one("#reset", Button).disabled = (
                profile.revision is None or not profile.saved
            )
            self.ready = profile.error is None and profile.effective.get("enabled") is True
            overrides = [
                f"{key} = {profile.effective[key]!s} (process environment)"
                for key in sorted(profile.environment)
                if key in profile.effective
            ]
            self.query_one("#effective-environment", Static).update(
                Redactor(secret_values(profile.effective)).clean("\n".join(overrides))
            )
            data = {**profile.effective, **profile.saved}
            settings = self._form(profile.schema_fields, data, saved=profile.saved)
            parent = self.query_one("#settings-form", Vertical)
            await parent.remove_children()
            await parent.mount(settings)
            self.dirty = False
        except Exception as error:
            if self.is_attached:
                self.query_one("#plugin-status", Static).update("Configuration unavailable")
            self._error(error)

    def _form(
        self, schema: FieldSpec, values: Values, *, saved: Values | None = None
    ) -> SchemaForm:
        return SchemaForm(
            schema,
            values,
            self.choice_policy,
            self.choices,
            saved=saved,
            save_secret=partial(self.api.set_secret, self.info.plugin_id),
        )

    async def choices(self, provider: str, query: str) -> list[str] | None:
        overrides = self._values("#settings-form", changed_only=True)
        return await self.api.choices(self.info.plugin_id, provider, query, overrides)

    def _values(self, parent: str, *, explicit: bool = True, changed_only: bool = False) -> Values:
        forms = list(self.query(f"{parent} SchemaForm"))
        if forms and isinstance(forms[0], SchemaForm):
            form = forms[0]
            return form.values(
                explicit=explicit, visible_only=not explicit, changed_only=changed_only
            )
        return {}

    def watch_ready(self) -> None:
        self._buttons()

    def watch_dirty(self) -> None:
        self._buttons()

    def watch_busy(self) -> None:
        self._buttons()

    def _buttons(self) -> None:
        for button in self.query("#save").results(Button):
            button.disabled = not (
                self.dirty and not self.busy and self.configuration and self.configuration.revision
            )
        for button in self.query("#inspect").results(Button):
            button.disabled = not (self.ready and not self.busy)
        for button in self.query("#preview").results(Button):
            button.disabled = not (self.ready and self.action_id and not self.busy)

    @on(SchemaForm.Edited)
    def edited(self, event: SchemaForm.Edited) -> None:
        parent = event.form.parent
        if parent is None or parent.id != "settings-form" or self.configuration is None:
            return
        try:
            self.dirty = event.form.values(explicit=True) != self.configuration.saved
        except (ValueError, RuntimeError):
            self.dirty = True

    @on(Select.Changed, "#action")
    def select_action(self, event: Select.Changed) -> None:
        key = event.value
        self.select(key if isinstance(key, str) else None)

    @work(exclusive=True, group="action-form")
    async def select(self, key: str | None) -> None:
        try:
            if self.action_id is not None:
                self.drafts[self.action_id] = self._values("#input-form", explicit=False)
            self.action_id = None
            self._buttons()
            target = self.query_one("#input-form", Vertical)
            await target.remove_children()
            if key is not None:
                schema = await self.api.schema(self.info.plugin_id, key)
                if self.is_attached:
                    await target.mount(self._form(schema, self.drafts.get(key, {})))
                    self.action_id = key
                    self._buttons()
        except Exception as error:
            self._error(error)

    @on(Button.Pressed, "#inspect")
    @work(exclusive=True, group="inspect")
    async def inspect_plugin(self) -> None:
        try:
            result = await self.api.inspect(self.info.plugin_id)
            if self.is_attached:
                if result.failure is not None:
                    self.post_message(self.Error(result.failure))
                lines = [result.message, *(resource.description() for resource in result.resources)]
                self.app.push_screen(Notice(Redactor().clean("\n\n".join(lines))))
        except Exception as error:
            self._error(error)

    @on(Button.Pressed, "#plugin-help")
    @work(exclusive=True, group="help")
    async def show_help(self) -> None:
        try:
            content = await self.api.help(self.info.plugin_id)
            if self.is_attached:
                if content is None:
                    self.notify("No help is installed for this extension")
                else:
                    self.app.push_screen(Help(content))
        except Exception as error:
            self._error(error)

    @on(Button.Pressed, "#save")
    def save(self) -> None:
        try:
            self.persist(self._values("#settings-form"))
        except (ValueError, RuntimeError) as error:
            self._error(error)

    @on(Button.Pressed, "#reset")
    @work(exclusive=True, group="reset")
    async def reset(self) -> None:
        if await self.app.push_screen_wait(
            Confirm(
                "Remove this extension settings from the selected dotenv document?",
                "Reset settings",
            )
        ):
            self.persist(None)

    @work(group="save")
    async def persist(self, values: Values | None) -> None:
        if self.busy or self.configuration is None or self.configuration.revision is None:
            return
        revision = self.configuration.revision
        self.busy = True
        try:
            profile = await self.api.save(self.info.plugin_id, values, revision)
            if self.is_attached:
                self.load(saved=profile)
                self.post_message(self.ConfigurationSaved())
        except Exception as error:
            self._error(error)
        finally:
            self.busy = False

    @on(Button.Pressed, "#preview")
    @work(exclusive=True, group="preview")
    async def preview(self) -> None:
        if self.action_id is None or self.busy or self.info.actions is None:
            return
        self.busy = True
        try:
            action_id = self.action_id
            action = next(row for row in self.info.actions if row.id == action_id)
            preview = await self.api.preview(
                ActionRequest(
                    plugin_id=self.info.plugin_id,
                    action_id=action_id,
                    inputs=self._values("#input-form", explicit=False),
                    overrides=self._values("#settings-form", changed_only=True),
                )
            )
            if not self.is_attached or self.action_id != action_id:
                return
            plan = preview.plan
            approval = plan.outcome is Outcome.READY and action.mode is not ActionMode.READ_ONLY
            lines = [
                plan.summary,
                *plan.warnings,
                *(
                    f"{item.kind} · {item.identity}\n  {item.before} → {item.after}"
                    for item in plan.resources
                ),
            ]
            lines = [Redactor().clean(line) for line in lines]
            if approval:
                if await self.app.push_screen_wait(Confirm("\n\n".join(lines), "Run action")):
                    self.post_message(self.Reviewed(preview))
            else:
                self.app.push_screen(Notice("\n\n".join(lines)))
        except Exception as error:
            self._error(error)
        finally:
            self.busy = False
