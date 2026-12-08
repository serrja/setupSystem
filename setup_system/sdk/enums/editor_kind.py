"""Semantic editors for the publicly supported field types."""

from __future__ import annotations

from enum import StrEnum


class EditorKind(StrEnum):
    TEXT = "string"
    PATH = "path"
    INTEGER = "integer"
    NUMBER = "number"
    BOOLEAN = "boolean"
    CHOICE = "choice"
    RECORD = "object"
    LIST = "array"
    SECRET_REFERENCE = "secret_reference"
    UNSUPPORTED = "unsupported"
