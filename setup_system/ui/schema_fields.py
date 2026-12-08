"""Collect values and synchronize visibility in Textual forms."""

from __future__ import annotations

from textual import on
from textual.app import ComposeResult
from textual.containers import Vertical
from textual.message import Message
from textual.widgets import Input, Select, SelectionList, Switch

from setup_system.sdk.enums.editor_kind import EditorKind
from setup_system.sdk.models.field_spec import FieldSpec
from setup_system.sdk.plugins import Values
from setup_system.ui.form_fields import Choices, SaveSecret, ValueEditor


class SchemaForm(Vertical):
    DEFAULT_CSS = "SchemaForm { height: auto; } .field-error { height: auto; color: $error; }"

    class Edited(Message):
        """The operation inputs or their effective visibility may have changed."""

        def __init__(self, form: SchemaForm) -> None:
            super().__init__()
            self.form = form

    def __init__(
        self,
        schema: FieldSpec,
        values: Values,
        choices: Choices | None = None,
        *,
        saved: Values | None = None,
        save_secret: SaveSecret | None = None,
    ) -> None:
        super().__init__()
        self.stored = {} if saved is None else dict(saved)
        model = schema
        self.required = model.required
        self.fields = [
            ValueEditor(key, spec, values.get(key, spec.default), choices, save_secret)
            for key, spec in sorted(model.properties.items(), key=lambda pair: pair[1].order)
        ]

    def compose(self) -> ComposeResult:
        yield from self.fields

    @on(ValueEditor.Edited)
    @on(Input.Changed)
    @on(Select.Changed)
    @on(Switch.Changed)
    @on(SelectionList.SelectedChanged)
    def update_conditions(self) -> None:
        self.post_message(self.Edited(self))
        current = {
            f.key: f.value()
            for f in self.fields
            if isinstance(f.control, (Input, Select, Switch))
            and f.spec.type not in (EditorKind.INTEGER, EditorKind.NUMBER)
        }
        for field in self.fields:
            dependencies = field.spec.ui.depends_on
            if dependencies and field.spec.ui.choice_provider:
                context = {k: current.get(k) for k in dependencies if isinstance(k, str)}
                if context != field.choice_dependencies:
                    field.choice_dependencies = context
                    field.refresh_choices("")
            for key, attribute in (("visible_when", "display"), ("enabled_when", "disabled")):
                conditions = (
                    field.spec.ui.visible_when
                    if key == "visible_when"
                    else field.spec.ui.enabled_when
                )
                if isinstance(conditions, dict) and conditions:
                    match = all(current.get(name) == value for name, value in conditions.items())
                    setattr(field, attribute, match if attribute == "display" else not match)

    def clear_errors(self) -> None:
        for editor in self.query(ValueEditor):
            editor.error_label.update("")

    def show_error(self, path: tuple[str | int, ...], message: str) -> None:
        fields = self.fields
        editor: ValueEditor | None = None
        for key in path:
            if isinstance(key, int):
                editor = fields[key] if 0 <= key < len(fields) else None
            else:
                editor = next((field for field in fields if field.key == key), None)
            if editor is None:
                return
            fields = editor.fields
        if editor is not None:
            editor.error_label.update(message)

    def values(
        self,
        *,
        explicit: bool = False,
        visible_only: bool = False,
        changed_only: bool = False,
    ) -> Values:
        result = {}
        for field in self.fields:
            if visible_only and not field.display:
                continue
            value = field.value()
            if value is None and not field.nullable and field.key not in self.required:
                continue
            if changed_only and value == field.initial:
                continue
            if not explicit or field.key in self.stored or value != field.initial:
                result[field.key] = value
        return result
