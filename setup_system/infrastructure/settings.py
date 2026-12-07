"""Persist current plugin preferences as a single TOML document."""

from __future__ import annotations

import os
import tempfile
import tomllib
from pathlib import Path

import tomlkit
from pydantic import TypeAdapter

from setup_system.sdk._validation import Values

values_adapter = TypeAdapter(Values)

_LIMIT = 1024 * 1024


class SettingsStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> Values:
        try:
            with self.path.open("rb") as stream:
                raw = stream.read(_LIMIT + 1)
        except FileNotFoundError:
            return {}
        if len(raw) > _LIMIT:
            raise ValueError("The saved settings exceed the size limit")
        return values_adapter.validate_python(tomllib.loads(raw.decode("utf-8")))

    def save(self, values: Values) -> None:
        # TOML has no null scalar. An unset optional field returns to its default.
        raw = tomlkit.dumps({key: value for key, value in values.items() if value is not None})
        if len(raw.encode()) > _LIMIT:
            raise ValueError("The new settings exceed the size limit")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=self.path.parent,
            delete=False,
        ) as stream:
            stage = Path(stream.name)
            try:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
                stream.close()
                stage.replace(self.path)
            finally:
                stage.unlink(missing_ok=True)
