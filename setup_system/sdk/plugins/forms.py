"""Normalize Pydantic field metadata without interpreting a generated schema."""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from types import UnionType
from typing import Annotated, Literal, Union, cast, get_args, get_origin
from uuid import UUID

from annotated_types import Ge, Gt, Le, Lt, MaxLen, MinLen
from pydantic import AnyUrl, BaseModel, IPvAnyAddress, IPvAnyNetwork, JsonValue, TypeAdapter
from pydantic.fields import FieldInfo

from setup_system.sdk.enums.editor_kind import EditorKind
from setup_system.sdk.enums.storage_scope import StorageScope
from setup_system.sdk.models.field_spec import FieldSpec
from setup_system.sdk.models.ui_hints import UIHints

_json_value = TypeAdapter[JsonValue](JsonValue)
_scalar_editors = {
    str: EditorKind.TEXT,
    Path: EditorKind.PATH,
    int: EditorKind.INTEGER,
    float: EditorKind.NUMBER,
    bool: EditorKind.BOOLEAN,
    UUID: EditorKind.TEXT,
    IPvAnyAddress: EditorKind.TEXT,
    IPvAnyNetwork: EditorKind.TEXT,
}


def _default(field: FieldInfo) -> JsonValue:
    if field.is_required():
        return None
    if field.default_factory in (list, tuple, set, frozenset):
        return []
    if field.default_factory is dict:
        return {}
    if field.default_factory is not None or field.default is None:
        return None
    return _json_value.validate_python(
        TypeAdapter(field.rebuild_annotation()).dump_python(field.default, mode="json")
    )


def _options(values: tuple[object, ...]) -> tuple[str | int, ...]:
    return tuple(value for value in values if isinstance(value, (str, int)))


def _describe(field: FieldInfo, scope: StorageScope) -> FieldSpec:
    metadata = list(field.metadata)
    annotation: object = field.annotation
    nullable = False
    if get_origin(annotation) in (Union, UnionType):
        options = get_args(annotation)
        nullable = type(None) in options
        branches = [option for option in options if option is not type(None)]
        if len(branches) == 1:
            inner = FieldInfo.from_annotation(branches[0])
            metadata.extend(inner.metadata)
            annotation = inner.annotation
    if get_origin(annotation) is Annotated:
        inner = FieldInfo.from_annotation(cast(type[object], annotation))
        metadata.extend(inner.metadata)
        annotation = inner.annotation
    hints = UIHints.model_validate(
        field.json_schema_extra.get("ui", {}) if isinstance(field.json_schema_extra, dict) else {}
    )
    hints = hints.model_copy(update={"storage": StorageScope.KEYRING if hints.secret else scope})
    kind = _scalar_editors.get(annotation, EditorKind.UNSUPPORTED)
    choices: tuple[str | int, ...] = ()
    items = None
    properties = {}
    required: frozenset[str] = frozenset()
    origin = get_origin(annotation)
    if origin is Literal:
        kind, choices = EditorKind.CHOICE, _options(get_args(annotation))
    elif isinstance(annotation, type) and issubclass(annotation, Enum):
        kind, choices = EditorKind.CHOICE, _options(tuple(member.value for member in annotation))
    elif isinstance(annotation, type) and issubclass(annotation, BaseModel):
        kind = EditorKind.RECORD
        properties = {
            field.validation_alias if isinstance(field.validation_alias, str) else name: _describe(
                field, scope
            )
            for name, field in annotation.model_fields.items()
        }
        required = frozenset(
            field.validation_alias if isinstance(field.validation_alias, str) else name
            for name, field in annotation.model_fields.items()
            if field.is_required()
        )
    elif origin in (list, tuple, set, frozenset) and get_args(annotation):
        kind = EditorKind.LIST
        items = _describe(FieldInfo.from_annotation(get_args(annotation)[0]), scope)
    elif isinstance(annotation, type) and issubclass(annotation, AnyUrl):
        kind = EditorKind.TEXT
    if hints.widget == "secret_reference":
        kind = EditorKind.SECRET_REFERENCE
    elif hints.choice_provider is not None and kind != EditorKind.LIST:
        kind = EditorKind.CHOICE

    minimum = next(
        (
            value.ge if isinstance(value, Ge) else value.gt
            for value in metadata
            if isinstance(value, (Ge, Gt))
        ),
        None,
    )
    maximum = next(
        (
            value.le if isinstance(value, Le) else value.lt
            for value in metadata
            if isinstance(value, (Le, Lt))
        ),
        None,
    )
    min_length = next((value.min_length for value in metadata if isinstance(value, MinLen)), None)
    max_length = next((value.max_length for value in metadata if isinstance(value, MaxLen)), None)
    return FieldSpec(
        type=kind,
        title=field.title or "",
        description=field.description or "",
        enum=choices,
        items=items,
        default=_default(field),
        nullable=nullable,
        minimum=float(minimum) if isinstance(minimum, (int, float)) else None,
        maximum=float(maximum) if isinstance(maximum, (int, float)) else None,
        minimum_items=min_length if kind == EditorKind.LIST else None,
        maximum_items=max_length if kind == EditorKind.LIST else None,
        minimum_length=min_length if kind != EditorKind.LIST else None,
        maximum_length=max_length if kind != EditorKind.LIST else None,
        properties=properties,
        required=required,
        ui=hints,
    )


def form_schema(model: type[BaseModel], scope: StorageScope) -> FieldSpec:
    return _describe(FieldInfo(annotation=model), scope)
