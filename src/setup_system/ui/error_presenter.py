"""Present the same complete diagnostic in the command line and Textual."""

import sys
from collections.abc import Iterator

from rich.text import Text
from setup_system_sdk.adapters.failure_reporting import (
    describe_causes,
    describe_failure,
    describe_traceback,
)
from setup_system_sdk.adapters.process_logs import diagnostic_directory, read_output
from setup_system_sdk.adapters.redaction import clean
from setup_system_sdk.contracts.enums.operation import Outcome
from setup_system_sdk.contracts.failures import FailureReport
from setup_system_sdk.contracts.operations import Result
from textual.events import Resize
from textual.geometry import Size
from textual.scroll_view import ScrollView
from textual.selection import Selection
from textual.strip import Strip

from setup_system.ui.diagnostic_view import WrappedRows


def report_text(detail: FailureReport) -> Iterator[str]:
    yield describe_failure(detail, include_traceback=False)
    if detail.cause:
        yield "\n" + describe_causes(detail.cause)
    for log in detail.logs:
        for channel in ("stderr", "stdout"):
            blocks = read_output(diagnostic_directory(), log, channel)
            first = next((part for part in blocks if part), "")
            if first:
                yield "\n" + channel + "\n"
                yield first
                yield from blocks
    if detail.cause:
        yield "\n" + describe_traceback(detail.cause)
    for related in detail.related:
        yield "\n\n"
        yield from report_text(related)


def show_cli(detail: FailureReport) -> None:
    for part in report_text(detail):
        sys.stderr.write(part)
    sys.stderr.write("\n")


def error_line(detail: FailureReport) -> str:
    return "".join(report_text(detail))


class ErrorPanel(ScrollView, can_focus=True):
    """Render only visible diagnostic rows and retain failures across progress updates."""

    ALLOW_SELECT = True
    DEFAULT_CSS = """
    ErrorPanel { height: auto; max-height: 50vh; overflow-y: auto; overflow-x: hidden; }
    """

    def __init__(self, *, id: str | None = None, classes: str | None = None) -> None:
        super().__init__(id=id, classes=classes)
        self.rows = WrappedRows()
        self.reports: tuple[FailureReport, ...] = ()
        self.status = ""
        self._has_failure = False
        self._wrapped_width = 0

    def _blocks(self) -> Iterator[str]:
        if not self.reports:
            yield self.status
        for index, report in enumerate(self.reports):
            if index:
                yield "\n\n"
            yield from report_text(report)

    def _rebuild(self) -> None:
        width = max(1, self.size.width - self.styles.scrollbar_size_vertical)
        try:
            self.rows.rebuild(self._blocks(), width)
        except OSError as error:
            # A full temporarily mounted filesystem must not terminate the rest of the UI.
            self.rows.close()
            self.rows = WrappedRows()
            summary = self.reports[0].message[:2048] if self.reports else self.status[:2048]
            self.rows.rebuild(
                (summary, f"\nDiagnostic view storage unavailable: {clean(str(error))}"), width
            )
        self._wrapped_width = width
        self.virtual_size = Size(width, self.rows.count)
        self.refresh(layout=True)

    def on_resize(self, event: Resize) -> None:
        if max(1, event.size.width - self.styles.scrollbar_size_vertical) != self._wrapped_width:
            self._rebuild()

    def on_unmount(self) -> None:
        self.rows.close()

    def render_line(self, y: int) -> Strip:
        index = self.scroll_offset.y + y
        line = Text(self.rows.at(index).removesuffix("\n"), style=self.rich_style)
        selection = self.text_selection
        if selection and (span := selection.get_span(index)):
            start, end = span
            line.stylize(
                self.screen.get_component_rich_style("screen--selection"),
                start,
                len(line) if end == -1 else end,
            )
        strip = Strip(line.render(self.app.console))
        return strip.crop_extend(0, self.size.width, self.rich_style).apply_offsets(0, index)

    def get_selection(self, selection: Selection) -> tuple[str, str] | None:
        first = selection.start.y if selection.start else 0
        last = selection.end.y if selection.end else self.rows.count - 1

        def selected() -> Iterator[str]:
            for i in range(max(first, 0), min(self.rows.count, last + 1)):
                row = self.rows.at(i)
                start, end = selection.get_span(i) or (0, -1)
                yield row[start:] if end == -1 else row[:end][start:]

        return "".join(selected()), "\n"

    def set_error(self, detail: FailureReport) -> None:
        self._has_failure = False
        self.set_errors([detail])

    def set_errors(self, reports: list[FailureReport]) -> None:
        if not self._has_failure:
            self._has_failure = True
            self.reports = tuple(reports)
            self._rebuild()
            self.scroll_home(animate=False)

    def show_result(self, result: Result) -> None:
        if result.failure:
            self.set_error(result.failure.model_copy(update={"outcome": result.outcome}))
        elif result.outcome in {
            Outcome.FAILED,
            Outcome.UNKNOWN_OUTCOME,
            Outcome.PARTIAL,
            Outcome.BLOCKED,
        }:
            self.clear_error()
            self.update(f"{result.outcome.value}: {result.message}")
            self._has_failure = True
        else:
            self.update(result.message)

    def update(self, content: str = "") -> None:
        if not self._has_failure:
            self.status = content
            self._rebuild()

    def clear_error(self) -> None:
        self._has_failure = False
        self.reports = ()
        self.update()
