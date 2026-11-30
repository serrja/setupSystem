"""Render a dependency import failure using only the installed host and stdlib."""

from collections.abc import Callable
from importlib import import_module


def render_startup_failure(failure: Exception) -> str:
    try:
        from setup_system.errors import normalize_failure
        from setup_system.ui.error_presenter import error_line
    except ImportError:
        # The wheel bundles the SDK's stdlib-only sanitizer for this boundary.
        try:
            clean: Callable[[str], str] = import_module("setup_system._startup_redaction").clean
        except ModuleNotFoundError:
            from setup_system_sdk.adapters.redaction import clean as sdk_clean

            clean = sdk_clean

        code = (
            "dependency_missing" if isinstance(failure, ModuleNotFoundError) else "internal_error"
        )
        lines = [f"Error [{code}] {clean(str(failure))}", "Stage: startup", "Traceback"]

        def trace(error: BaseException, seen: set[int], indent: str) -> None:
            if id(error) in seen:
                return
            seen = {*seen, id(error)}
            lines.append(f"{indent}{type(error).__name__}: {clean(str(error))}")
            frame = error.__traceback__
            while frame:
                source = frame.tb_frame.f_code
                lines.append(
                    clean(f"{indent}  {source.co_filename}:{frame.tb_lineno} in {source.co_name}")
                )
                frame = frame.tb_next
            if isinstance(error, BaseExceptionGroup):
                for child in error.exceptions:
                    trace(child, seen, indent + "  ")
            prior = error.__cause__ or (None if error.__suppress_context__ else error.__context__)
            if prior:
                trace(prior, seen, indent + "  ")

        trace(failure, set(), "")
        return "\n".join(lines)
    return error_line(normalize_failure(failure, stage="startup"))
