"""Path facts scoped to a single application or standalone operation."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from setup_system.sdk.errors import SetupError
from setup_system.sdk.errors.catalog import ERROR_PLATFORM_CONTEXT_UNAVAILABLE
from setup_system.sdk.models.app_paths import AppPaths
from setup_system.sdk.models.user_paths import UserPaths

_current_user: ContextVar[UserPaths | None] = ContextVar("current_user_paths", default=None)
_current_app: ContextVar[AppPaths | None] = ContextVar("current_app_paths", default=None)


def require_user_paths(current: UserPaths | None) -> UserPaths:
    if current is None:
        raise SetupError(ERROR_PLATFORM_CONTEXT_UNAVAILABLE)
    return current


def user_paths() -> UserPaths:
    return require_user_paths(_current_user.get())


def application_paths() -> AppPaths:
    current = _current_app.get()
    if current is None:
        raise SetupError(ERROR_PLATFORM_CONTEXT_UNAVAILABLE)
    return current


@contextmanager
def using_user_paths(user: UserPaths | None) -> Iterator[None]:
    token = _current_user.set(user)
    try:
        yield
    finally:
        _current_user.reset(token)


@contextmanager
def using_paths(user: UserPaths | None, app: AppPaths) -> Iterator[None]:
    token = _current_app.set(app)
    try:
        with using_user_paths(user):
            yield
    finally:
        _current_app.reset(token)
