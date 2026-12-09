"""Textual editors for the SDK's supported subset of Pydantic field metadata."""

from __future__ import annotations

import asyncio
import math
from collections.abc import Awaitable, Callable
from typing import Literal

from pydantic import JsonValue, SecretStr
from textual import on, work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widgets import Button, Input, Label, Select, SelectionList, Static, Switch

from setup_system.diagnostics import Redactor, present_error
from setup_system.sdk.enums.editor_kind import EditorKind
from setup_system.sdk.models.error_report import ErrorReport
from setup_system.sdk.models.field_spec import FieldSpec
from setup_system.sdk.plugins import Values
from setup_system.ui.choice_results import ChoicePolicy, ChoiceResults
from setup_system.ui.plugin_dialogs import SecretPrompt

type Choices = Callable[[str, str], Awaitable[list[str] | None]]
type SaveSecret = Callable[[SecretStr], Awaitable[str]]


class ValueEditor(Vertical):
    class Edited(Message):
        """The collection of rows changed."""

    class Failed(Message):
        def __init__(self, report: ErrorReport) -> None:
            super().__init__()
            self.report = report

    DEFAULT_CSS = """
    ValueEditor { height: auto; margin-bottom: 1; }
    ValueEditor .description { color: $text-muted; height: auto; }
    ValueEditor .entries, ValueEditor .nested { height: auto; padding-left: 2; }
    ValueEditor .row { height: auto; }
    ValueEditor .row > ValueEditor { width: 1fr; }
    ValueEditor .remove { width: 8; min-width: 8; }
    """

    include_switch = False
    supplies_dependency = False

    def __init__(
        self,
        key: str,
        spec: FieldSpec,
        value: JsonValue,
        policy: ChoicePolicy,
        choices: Choices | None = None,
        save_secret: SaveSecret | None = None,
    ) -> None:
        super().__init__()
        self.key = key
        self.spec = spec
        self.nullable = spec.nullable
        self.optional_switch: Switch | None = None
        self.error_label = Static("", classes="field-error", markup=False)
        self.label = spec.title or key
        self.initial = value
        self.choice_policy = policy
        self.choices = choices
        self.save_secret = save_secret
        self.fields: list[ValueEditor] = []

    def child(self, key: str, spec: FieldSpec, value: JsonValue) -> ValueEditor:
        return editor(key, spec, value, self.choice_policy, self.choices, self.save_secret)

    def update_dependencies(self, values: Values) -> None:
        """Only an editor with computed choices reacts to dependency changes."""

    def compose(self) -> ComposeResult:
        spec = self.spec
        value = self.initial
        units = spec.ui.units
        yield Label(f"{self.label} ({units})" if units else self.label, markup=False)
        yield self.error_label
        if self.nullable and self.include_switch:
            yield Label("Set a value")
            self.optional_switch = Switch(value=value is not None)
            yield self.optional_switch
        if spec.description:
            yield Static(spec.description, markup=False, classes="description")
        constraints = []
        if spec.minimum is not None:
            constraints.append(f"Minimum {spec.minimum:g}")
        if spec.maximum is not None:
            constraints.append(f"Maximum {spec.maximum:g}")
        if spec.minimum_length is not None:
            constraints.append(f"At least {spec.minimum_length} characters")
        if spec.maximum_length is not None:
            constraints.append(f"Up to {spec.maximum_length} characters")
        if spec.minimum_items is not None:
            constraints.append(f"Select at least {spec.minimum_items}")
        if constraints:
            yield Static(" · ".join(constraints), markup=False, classes="description")
        yield from self.controls()

    def controls(self) -> ComposeResult:
        raise NotImplementedError

    def value(self) -> JsonValue:
        if self.optional_switch is not None and not self.optional_switch.value:
            return None
        return self.read()

    def read(self) -> JsonValue:
        raise NotImplementedError


class TextEditor(ValueEditor):
    include_switch = True
    supplies_dependency = True

    def controls(self) -> ComposeResult:
        kinds: dict[EditorKind, Literal["integer", "number", "text"]] = {
            EditorKind.INTEGER: "integer",
            EditorKind.NUMBER: "number",
        }
        self.control = Input(
            "" if self.initial is None else str(self.initial),
            type=kinds.get(self.spec.type, "text"),
            max_length=self.spec.maximum_length or 0,
            disabled=self.spec.ui.readonly,
            password=self.spec.ui.secret,
        )
        yield self.control

    def read(self) -> JsonValue:
        raw = self.control.value
        try:
            if self.spec.type is EditorKind.INTEGER:
                return int(raw)
            if self.spec.type is EditorKind.NUMBER:
                parsed = float(raw)
                return parsed if math.isfinite(parsed) else raw
        except ValueError:
            pass
        return raw


class BooleanEditor(ValueEditor):
    include_switch = True
    supplies_dependency = True

    def controls(self) -> ComposeResult:
        self.control = Switch(value=self.initial is True, disabled=self.spec.ui.readonly)
        yield self.control

    def read(self) -> bool:
        return self.control.value


class RecordEditor(ValueEditor):
    include_switch = True

    def controls(self) -> ComposeResult:
        record = self.initial if isinstance(self.initial, dict) else {}
        with Vertical(classes="nested"):
            for name, spec in self.spec.properties.items():
                child = self.child(name, spec, record.get(name, spec.default))
                self.fields.append(child)
                yield child

    def read(self) -> Values:
        return {
            field.key: value
            for field in self.fields
            if (value := field.value()) is not None
            or field.nullable
            or field.key in self.spec.required
        }


class ListEditor(ValueEditor):
    include_switch = True

    def controls(self) -> ComposeResult:
        self.entries = Vertical(classes="entries")
        selected = self.initial if isinstance(self.initial, list) else []
        with self.entries:
            for item in selected:
                yield self._row(item)
        yield Button("Add entry", classes="add", disabled=self.spec.ui.readonly)

    def _row(self, value: JsonValue) -> Horizontal:
        assert self.spec.items is not None
        child = self.child(self.key, self.spec.items, value)
        self.fields.append(child)
        return Horizontal(child, Button("Remove", classes="remove"), classes="row")

    @on(Button.Pressed, ".add")
    async def add(self, event: Button.Pressed) -> None:
        event.stop()
        if self.spec.maximum_items is None or len(self.fields) < self.spec.maximum_items:
            await self.entries.mount(self._row(None))
            self.post_message(self.Edited())

    @on(Button.Pressed, ".remove")
    async def remove_entry(self, event: Button.Pressed) -> None:
        event.stop()
        row = event.button.parent
        if isinstance(row, Horizontal):
            self.fields.remove(row.query_one(ValueEditor))
            await row.remove()
            self.post_message(self.Edited())

    def read(self) -> list[JsonValue]:
        return [field.value() for field in self.fields]


class SecretEditor(ValueEditor):
    def controls(self) -> ComposeResult:
        self.control = Input(
            "" if self.initial is None else str(self.initial),
            disabled=True,
            placeholder="No stored reference",
        )
        yield self.control
        yield Button("Set secret", classes="set-secret", disabled=self.save_secret is None)

    @on(Button.Pressed, ".set-secret")
    @work(exit_on_error=False)
    async def set_secret(self, event: Button.Pressed) -> None:
        event.stop()
        if self.save_secret is None:
            return
        secret = await self.app.push_screen_wait(SecretPrompt(self.label))
        if secret is None:
            return
        try:
            reference = await self.save_secret(secret)
            if self.is_attached:
                self.control.value = reference
        except Exception as failure:
            if self.is_attached:
                report = present_error(failure, Redactor((secret.get_secret_value(),)))
                self.error_label.update("Could not save this secret reference")
                self.post_message(self.Failed(report))

    def read(self) -> str | None:
        return self.control.value or None


class UnsupportedEditor(ValueEditor):
    def controls(self) -> ComposeResult:
        yield Static("This field requires a compatible plugin editor.", markup=False)

    def read(self) -> JsonValue:
        return self.initial


class ChoiceEditor(ValueEditor):
    """Own only the query, request identity and pagination of dynamic choices."""

    def compose(self) -> ComposeResult:
        self.results = ChoiceResults(self.choice_policy.page_size)
        self.dependencies: Values | None = None
        self.query_text = ""
        self.more = Button("Load more choices", classes="more-choices")
        self.more.display = False
        yield from super().compose()
        if self.spec.ui.choice_provider:
            yield self.more

    def query_field(self) -> ComposeResult:
        if self.spec.ui.choice_provider:
            yield Input(placeholder="Filter available choices", classes="choice-query")

    def on_mount(self) -> None:
        if self.spec.ui.choice_provider:
            self.refresh_choices("")

    def update_dependencies(self, values: Values) -> None:
        if self.spec.ui.depends_on and self.spec.ui.choice_provider:
            context = {key: values.get(key) for key in self.spec.ui.depends_on}
            if context != self.dependencies:
                self.dependencies = context
                self.refresh_choices(self.query_text)

    @on(Input.Changed, ".choice-query")
    def filter_choices(self, event: Input.Changed) -> None:
        event.stop()
        self.query_text = event.value
        self.refresh_choices(event.value)

    @work(exclusive=True, group="choices", exit_on_error=False)
    async def refresh_choices(self, query: str) -> None:
        provider = self.spec.ui.choice_provider
        if self.choices is None or provider is None:
            return
        generation = self.results.begin()
        self.error_label.update("Loading choices…")
        await asyncio.sleep(self.choice_policy.debounce_seconds)
        try:
            options = await self.choices(provider, query)
        except Exception as error:
            if self.is_attached and generation == self.results.generation:
                self.error_label.update("Could not load choices")
                self.post_message(self.Failed(present_error(error, Redactor())))
            return
        if self.is_attached and generation == self.results.generation:
            self.error_label.update("No matches" if options is None else "")
            self.results.replace(options)
            self.display_options(self.results.visible())
            self.more.display = self.results.has_more

    @on(Button.Pressed, ".more-choices")
    def load_more(self, event: Button.Pressed) -> None:
        event.stop()
        self.results.extend()
        self.display_options(self.results.visible())
        if not self.results.has_more and self.more.has_focus:
            self.focus_options()
        self.more.display = self.results.has_more

    def display_options(self, options: list[str]) -> None:
        raise NotImplementedError

    def focus_options(self) -> None:
        raise NotImplementedError


class SelectEditor(ChoiceEditor):
    supplies_dependency = True

    def controls(self) -> ComposeResult:
        yield from self.query_field()
        options = list(map(str, self.spec.enum))
        value = None if self.initial is None else str(self.initial)
        if self.spec.ui.choice_provider and value is not None and value not in options:
            options.append(value)
        self.control = Select[str](
            [(item, item) for item in options],
            value=value if value is not None and value in options else Select.BLANK,
            allow_blank=True,
            disabled=self.spec.ui.readonly,
        )
        yield self.control
        self.custom = None
        if self.spec.ui.choice_provider and self.spec.ui.allow_custom:
            self.custom = Input(
                placeholder="Custom value",
                max_length=self.spec.maximum_length or 0,
                disabled=self.spec.ui.readonly,
            )
            yield self.custom

    def display_options(self, options: list[str]) -> None:
        previous = self.control.value
        if isinstance(previous, str) and previous not in options:
            options = [previous, *options]
        with self.prevent(Select.Changed):
            self.control.set_options([(value, value) for value in options])
            if isinstance(previous, str):
                self.control.value = previous

    def focus_options(self) -> None:
        self.control.focus()

    def read(self) -> JsonValue:
        if self.custom is not None and self.custom.value:
            return self.custom.value
        selected = self.control.value
        if not isinstance(selected, str):
            return None
        return next((value for value in self.spec.enum if str(value) == selected), selected)


class SelectionEditor(ChoiceEditor):
    include_switch = True

    def controls(self) -> ComposeResult:
        assert self.spec.items is not None
        self.items = {str(item): item for item in self.spec.items.enum}
        selected = list(map(str, self.initial)) if isinstance(self.initial, list) else []
        display = list(dict.fromkeys([*selected, *self.items]))
        yield from self.query_field()
        self.control = SelectionList[str](
            *[(item, item, item in selected) for item in display],
            disabled=self.spec.ui.readonly,
        )
        yield self.control

    def display_options(self, options: list[str]) -> None:
        selected = set(self.control.selected)
        display = list(dict.fromkeys([*self.control.selected, *options]))
        with self.prevent(SelectionList.SelectedChanged):
            self.control.clear_options()
            self.control.add_options([(item, item, item in selected) for item in display])

    def focus_options(self) -> None:
        self.control.focus()

    def read(self) -> list[JsonValue]:
        return [self.items.get(entry, entry) for entry in self.control.selected]


_EDITORS: dict[EditorKind, type[ValueEditor]] = {
    EditorKind.SECRET_REFERENCE: SecretEditor,
    EditorKind.RECORD: RecordEditor,
    EditorKind.LIST: ListEditor,
    EditorKind.CHOICE: SelectEditor,
    EditorKind.BOOLEAN: BooleanEditor,
    EditorKind.TEXT: TextEditor,
    EditorKind.PATH: TextEditor,
    EditorKind.INTEGER: TextEditor,
    EditorKind.NUMBER: TextEditor,
    EditorKind.UNSUPPORTED: UnsupportedEditor,
}


def editor(
    key: str,
    spec: FieldSpec,
    value: JsonValue,
    policy: ChoicePolicy,
    choices: Choices | None,
    save_secret: SaveSecret | None,
) -> ValueEditor:
    cls = _EDITORS[spec.type]
    if (
        spec.type is EditorKind.LIST
        and spec.items is not None
        and (spec.items.enum or spec.ui.choice_provider)
    ):
        cls = SelectionEditor
    return cls(key, spec, value, policy, choices, save_secret)
