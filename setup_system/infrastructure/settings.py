"""Read and update an explicitly selected dotenv document."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import stat
import tempfile
from collections.abc import Mapping
from pathlib import Path

from dotenv import set_key, unset_key
from dotenv.parser import parse_stream
from filelock import FileLock, Timeout
from pydantic import JsonValue, TypeAdapter, ValidationError
from pydantic_settings import BaseSettings, EnvSettingsSource, SettingsError

from setup_system.errors.catalog import (
    ERROR_CONFIGURATION_VALUE_INVALID,
    ERROR_DOTENV_CONFLICT,
    ERROR_DOTENV_INVALID,
    ERROR_DOTENV_IO,
    ERROR_DOTENV_REQUIRED,
)
from setup_system.sdk._validation import Values
from setup_system.sdk.errors import SetupError

_values = TypeAdapter(Values)
_key = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _parse(raw: bytes) -> dict[str, str]:
    values: dict[str, str] = {}
    seen: set[str] = set()
    for entry in parse_stream(io.StringIO(raw.decode("utf-8"))):
        if entry.error or (entry.key is not None and not _key.fullmatch(entry.key)):
            raise SetupError(
                ERROR_DOTENV_INVALID, f"Invalid dotenv entry on line {entry.original.line}"
            )
        if entry.key is None:
            continue
        key = entry.key.upper()
        if key in seen or entry.value is None:
            raise SetupError(ERROR_DOTENV_INVALID, f"Duplicate or valueless dotenv key {key}")
        seen.add(key)
        values[entry.key] = entry.value
    return values


def _read(path: Path) -> bytes:
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        if path.is_symlink():
            raise SetupError(ERROR_DOTENV_IO)
        with os.fdopen(os.open(path, flags), "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise SetupError(ERROR_DOTENV_IO)
            return stream.read()
    except FileNotFoundError:
        return b""
    except OSError:
        raise SetupError(ERROR_DOTENV_IO) from None


def _revision(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _env_value(value: JsonValue) -> str:
    return (
        value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, allow_nan=False)
    )


class SettingsStore:
    def __init__(self, path: Path | None) -> None:
        self.path = path

    def load(self) -> tuple[dict[str, str], str]:
        raw = _read(self.path) if self.path is not None else b""
        try:
            return _parse(raw), _revision(raw)
        except UnicodeError:
            raise SetupError(ERROR_DOTENV_INVALID) from None

    def save(self, remove: set[str], update: Mapping[str, str], revision: str) -> None:
        path = self.path
        if path is None:
            raise SetupError(ERROR_DOTENV_REQUIRED)
        try:
            # Competing writers return a conflict instead of blocking the UI on a file lock.
            with FileLock(path.with_name(path.name + ".lock"), timeout=0):
                self._replace(path, remove, update, revision)
        except Timeout:
            raise SetupError(ERROR_DOTENV_CONFLICT) from None
        except OSError:
            raise SetupError(ERROR_DOTENV_IO) from None

    @staticmethod
    def _replace(path: Path, remove: set[str], update: Mapping[str, str], revision: str) -> None:
        raw = _read(path)
        if _revision(raw) != revision:
            raise SetupError(ERROR_DOTENV_CONFLICT)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            stage = Path(stream.name)
            try:
                stream.write(raw)
                stream.close()
                for key in sorted(remove):
                    unset_key(stage, key)
                for key, value in sorted(update.items()):
                    set_key(stage, key, value, quote_mode="always")
                os.chmod(stage, 0o600)
                if _parse(_read(stage)) != {
                    **{k: v for k, v in _parse(raw).items() if k not in remove},
                    **update,
                }:
                    raise SetupError(ERROR_DOTENV_INVALID)
                with stage.open("rb") as written:
                    os.fsync(written.fileno())
                if _revision(_read(path)) != revision:
                    raise SetupError(ERROR_DOTENV_CONFLICT)
                stage.replace(path)
            finally:
                stage.unlink(missing_ok=True)


def _environment_source(model: type[BaseSettings]) -> EnvSettingsSource:
    return EnvSettingsSource(model, env_parse_none_str="null")


def dotenv_fields(
    model: type[BaseSettings],
    document: Mapping[str, str],
    excluded: tuple[str, ...] = (),
) -> Values:
    source = _environment_source(model)
    prefix = source.env_prefix.upper()
    known = {name.upper() for name in model.model_fields}
    values = _owned_keys(document, prefix, known, excluded)

    source.env_vars = {key: value for key, value in values.items() if value != "null"}
    decoded = _source_fields(source)
    for key, value in values.items():
        if value == "null":
            _set_null(decoded, key[len(prefix) :].split("__"))
    return decoded


def _set_null(values: Values, path: list[str]) -> None:
    for key in path[:-1]:
        child = values.setdefault(key, {})
        if not isinstance(child, dict):
            raise SetupError(ERROR_CONFIGURATION_VALUE_INVALID, "__".join(path).upper())
        values = child
    values[path[-1]] = None


def _owned_keys(
    document: Mapping[str, str], prefix: str, known: set[str], excluded: tuple[str, ...]
) -> dict[str, str]:
    values = {}
    for key, value in document.items():
        name = key.upper()
        if not name.startswith(prefix) or name.startswith(excluded):
            continue
        if name[len(prefix) :].split("__", 1)[0] not in known:
            raise SetupError(ERROR_CONFIGURATION_VALUE_INVALID, name)
        values[key.lower()] = value
    return values


def _source_fields(source: EnvSettingsSource) -> Values:
    try:
        return _values.validate_python(source())
    except (SettingsError, ValidationError):
        # The source exception can include raw JSON and secret input.
        raise SetupError(ERROR_CONFIGURATION_VALUE_INVALID, source.env_prefix.upper()) from None


def _overlay(base: Values, overlay: Values) -> Values:
    values = dict(base)
    for key, incoming in overlay.items():
        previous = values.get(key)
        values[key] = (
            _overlay(previous, incoming)
            if isinstance(previous, dict) and isinstance(incoming, dict)
            else incoming
        )
    return values


def editable_settings(model: type[BaseSettings], values: Values) -> Values:
    result: Values = {}
    for key, value in values.items():
        field = model.model_fields[key]
        adapter = TypeAdapter[JsonValue](field.rebuild_annotation())
        try:
            result[key] = adapter.dump_python(adapter.validate_python(value), mode="json")
        except ValidationError:
            result[key] = value
    return result


def effective_settings[T: BaseSettings](
    model: type[T],
    saved: Values,
    overrides: Values | None = None,
    *,
    excluded: tuple[str, ...] = (),
) -> tuple[T, frozenset[str]]:
    source = _environment_source(model)
    _owned_keys(
        os.environ, source.env_prefix.upper(), {key.upper() for key in model.model_fields}, excluded
    )
    environment = _source_fields(source)
    values = _overlay(_overlay(saved, environment), overrides or {})
    try:
        return model.model_validate(values), frozenset(environment)
    except ValidationError as error:
        keys = sorted(
            {
                source.env_prefix.upper() + "__".join(str(part).upper() for part in item["loc"])
                for item in error.errors(
                    include_input=False, include_context=False, include_url=False
                )
            }
        )
        raise SetupError(
            ERROR_CONFIGURATION_VALUE_INVALID, "Missing or invalid: " + ", ".join(keys)
        ) from None


def dotenv_update(
    model: type[BaseSettings], current: Mapping[str, str], values: Values | None
) -> tuple[set[str], dict[str, str]]:
    prefix = str(model.model_config["env_prefix"]).upper()
    original = editable_settings(model, dotenv_fields(model, current))
    desired = values or {}
    changed = {
        name.upper()
        for name in set(original) | set(desired)
        if name not in original or name not in desired or original[name] != desired[name]
    }
    encoded = {
        prefix + key.upper(): _env_value(value)
        for key, value in desired.items()
        if key.upper() in changed
    }
    removed = {
        key
        for key in current
        if key.upper().startswith(prefix)
        and key.upper()[len(prefix) :].split("__", 1)[0] in changed
    } - encoded.keys()
    return removed, encoded
