"""Textual editors for the SDK's supported subset of Pydantic field metadata."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Literal

from pydantic import JsonValue, SecretStr
from textual import on, work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.widgets import Button, Input, Label, Select, SelectionList, Static, Switch

from setup_system.configuration.defaults import UI_CHOICE_DEBOUNCE_SECONDS
from setup_system.diagnostics import Redactor, present_error
from setup_system.sdk.enums.editor_kind import EditorKind
from setup_system.sdk.models.error_report import ErrorReport
from setup_system.sdk.models.field_spec import FieldSpec
from setup_system.sdk.plugins import Values
from setup_system.ui.choice_results import ChoiceResults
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

    def __init__(
        self,
        key: str,
        spec: FieldSpec,
        value: JsonValue,
        choices: Choices | None = None,
        save_secret: SaveSecret | None = None,
    ) -> None:
        super().__init__()
        self.key = key
        self.spec = spec
        self.nullable = spec.nullable
        self.optional_switch: Switch | None = None
        self.error_label = Static("", classes="field-error", markup=False)
        self.label = spec.title or self.spec.title or key
        self.initial = value
        self.choice_dependencies: Values | None = None
        self.choices = choices
        self.save_secret = save_secret
        self.fields: list[ValueEditor] = []
        self.selected_choices = [str(v) for v in value] if isinstance(value, list) else []
        self.visible_choices: set[str] = set()
        self.control: Input | Switch | Select[str] | SelectionList[str] | None = None
        self.entries = Vertical(classes="entries")
        self.custom: Input | None = None
        self.results = ChoiceResults()
        self.more = Button("Load more choices", classes="more-choices")
        self.more.display = False
        self.editors = {
            EditorKind.SECRET_REFERENCE: self._secret,
            EditorKind.RECORD: self._record,
            EditorKind.LIST: self._list,
            EditorKind.CHOICE: self._choice,
            EditorKind.BOOLEAN: self._bool,
            EditorKind.TEXT: self._input,
            EditorKind.PATH: self._input,
            EditorKind.INTEGER: self._input,
            EditorKind.NUMBER: self._input,
            EditorKind.UNSUPPORTED: self._unsupported,
        }

    def child(self, key: str, spec: FieldSpec, value: JsonValue) -> ValueEditor:
        return ValueEditor(key, spec, value, self.choices, self.save_secret)

    def _row(self, value: JsonValue) -> Horizontal:
        assert self.spec.items
        child = self.child(self.key, self.spec.items, value)
        self.fields.append(child)
        return Horizontal(child, Button("Remove", classes="remove"), classes="row")

    def compose(self) -> ComposeResult:
        spec = self.spec
        value = self.initial
        units = spec.ui.units
        yield Label(f"{self.label} ({units})" if units else self.label, markup=False)
        yield self.error_label
        if self.nullable and spec.type in (EditorKind.BOOLEAN, EditorKind.LIST, EditorKind.RECORD):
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
        yield from self.editors[spec.type]()
        if spec.ui.choice_provider:
            yield self.more

    def _secret(self) -> ComposeResult:
        self.control = Input(
            "" if self.initial is None else str(self.initial),
            disabled=True,
            placeholder="No stored reference",
        )
        yield self.control
        yield Button("Set secret", classes="set-secret", disabled=self.save_secret is None)

    def _record(self) -> ComposeResult:
        record = self.initial if isinstance(self.initial, dict) else {}
        with Vertical(classes="nested"):
            for name, field in self.spec.properties.items():
                child = self.child(name, field, record.get(name, field.default))
                self.fields.append(child)
                yield child

    def _list(self) -> ComposeResult:
        assert self.spec.items
        selected = self.initial if isinstance(self.initial, list) else []
        enum = self.spec.items.enum
        provider = self.spec.ui.choice_provider
        if enum or provider:
            if provider:
                yield Input(placeholder="Filter available choices", classes="choice-query")
            self.visible_choices = set(map(str, enum))
            self.control = SelectionList[str](
                *[(str(item), str(item), item in selected) for item in enum],
                disabled=self.spec.ui.readonly,
            )
            yield self.control
            return
        with self.entries:
            for item in selected:
                yield self._row(item)
        yield Button("Add entry", classes="add", disabled=self.spec.ui.readonly)

    def _choice(self) -> ComposeResult:
        spec = self.spec
        options = list(map(str, spec.enum))
        value = self.initial
        if spec.ui.choice_provider:
            yield Input(placeholder="Filter available choices", classes="choice-query")
            if value is not None and str(value) not in options:
                options.append(str(value))
        self.control = Select[str](
            [(item, item) for item in options],
            value=str(value) if value is not None and str(value) in options else Select.BLANK,
            allow_blank=True,
            disabled=spec.ui.readonly,
        )
        yield self.control
        if spec.ui.choice_provider and spec.ui.allow_custom:
            self.custom = Input(
                placeholder="Custom value",
                max_length=spec.maximum_length or 0,
                disabled=spec.ui.readonly,
            )
            yield self.custom

    def _bool(self) -> ComposeResult:
        self.control = Switch(value=bool(self.initial), disabled=self.spec.ui.readonly)
        yield self.control

    def _input(self) -> ComposeResult:
        spec = self.spec
        field_type: Literal["integer", "number", "text"] = (
            "integer"
            if spec.type is EditorKind.INTEGER
            else "number"
            if spec.type is EditorKind.NUMBER
            else "text"
        )
        self.control = Input(
            "" if self.initial is None else str(self.initial),
            type=field_type,
            max_length=spec.maximum_length or 0,
            disabled=spec.ui.readonly,
            password=spec.ui.secret,
        )
        yield self.control

    def _unsupported(self) -> ComposeResult:
        yield Static("This field requires a compatible plugin editor.", markup=False)

    @on(Button.Pressed, ".set-secret")
    @work(exit_on_error=False)
    async def set_secret(self, event: Button.Pressed) -> None:
        event.stop()
        if self.save_secret is None or not isinstance(self.control, Input):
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

    def on_mount(self) -> None:
        if self.spec.ui.choice_provider:
            self.refresh_choices("")

    @on(Input.Changed, ".choice-query")
    def filter_choices(self, event: Input.Changed) -> None:
        event.stop()
        self.refresh_choices(event.value)

    @work(exclusive=True, group="choices", exit_on_error=False)
    async def refresh_choices(self, query: str) -> None:
        provider = self.spec.ui.choice_provider
        if (
            not self.choices
            or not isinstance(provider, str)
            or not isinstance(self.control, (Select, SelectionList))
        ):
            return
        generation = self.results.begin()
        self.error_label.update("Loading choices…")
        await asyncio.sleep(UI_CHOICE_DEBOUNCE_SECONDS)
        try:
            options = await self.choices(provider, query)
        except Exception as failure:
            if self.is_attached and generation == self.results.generation:
                self.error_label.update("Could not load choices")
                self.post_message(self.Failed(present_error(failure, Redactor())))
            return
        if not self.is_attached or generation != self.results.generation:
            return
        self.error_label.update("No matches" if options is None else "")
        self.results.replace(options)
        self._display_choices()

    @on(Button.Pressed, ".more-choices")
    def load_more(self, event: Button.Pressed) -> None:
        event.stop()
        self.results.extend()
        self._display_choices()

    def _display_choices(self) -> None:
        display = self.results.visible()
        self.more.display = self.results.has_more
        if isinstance(self.control, SelectionList):
            selected = self._selection(self.control)
            self.selected_choices = selected
            display = list(dict.fromkeys([*selected, *display]))
            self.visible_choices = set(display)
            with self.prevent(SelectionList.SelectedChanged):
                self.control.clear_options()
                self.control.add_options([(item, item, item in selected) for item in display])
            return
        if not isinstance(self.control, Select):
            return
        previous = self.control.value
        if isinstance(previous, str) and previous not in display:
            display = [previous, *display]
        with self.prevent(Select.Changed):
            self.control.set_options([(value, value) for value in display])
            if isinstance(previous, str):
                self.control.value = previous

    def _selection(self, control: SelectionList[str]) -> list[str]:
        return list(
            dict.fromkeys(
                [
                    *(v for v in self.selected_choices if v not in self.visible_choices),
                    *control.selected,
                ]
            )
        )

    def value(self) -> JsonValue:
        spec = self.spec
        if self.optional_switch is not None and not self.optional_switch.value:
            return None
        if spec.type is EditorKind.RECORD:
            return {
                field.key: value
                for field in self.fields
                if (value := field.value()) is not None
                or field.nullable
                or field.key in spec.required
            }
        if isinstance(self.control, SelectionList):
            choices = self.spec.items.enum if self.spec.items else []
            return [
                next((v for v in choices if str(v) == entry), entry)
                for entry in self._selection(self.control)
            ]
        if spec.type is EditorKind.LIST:
            return [item.value() for item in self.fields]
        if isinstance(self.control, Switch):
            return self.control.value
        if isinstance(self.control, Select):
            if self.custom and self.custom.value:
                return self.custom.value
            if self.control.value is Select.BLANK:
                return None
            return next(
                (value for value in spec.enum if str(value) == self.control.value),
                str(self.control.value),
            )
        if isinstance(self.control, Input):
            raw = self.control.value
            return None if raw == "" and (self.nullable or self.initial is None) else raw
        if self.initial is None:
            raise ValueError(f"Unsupported field {self.label}")
        return self.initial
