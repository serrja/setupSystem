"""Read the installed workstation guides without opening a browser."""

from typing import ClassVar

from textual import on
from textual.app import ComposeResult
from textual.binding import BindingType
from textual.containers import VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Markdown, Select

TOPICS = {"help": "Plugin help", "settings_reference": "Settings reference"}


class Help(ModalScreen[None]):
    BINDINGS: ClassVar[list[BindingType]] = [("escape", "close", "Close")]

    def __init__(self, topics: dict[str, str]) -> None:
        super().__init__()
        self.topics = topics

    def compose(self) -> ComposeResult:
        yield Select(
            [(label, key) for key, label in TOPICS.items()],
            value="help",
            allow_blank=False,
            id="help-topic",
        )
        with VerticalScroll():
            yield Markdown(open_links=False)
        yield Button("Close help", id="help-close")

    @on(Select.Changed)
    def show_topic(self, event: Select.Changed) -> None:
        key = event.value
        if isinstance(key, str) and key in TOPICS and self.is_active:
            self.run_worker(self.read_topic(key), group="help-topic", exclusive=True)

    async def read_topic(self, key: str) -> None:
        if not self.app.is_running or not self.is_active:
            return
        markdown = self.query_one(Markdown)
        content = self.topics[key]
        if self.app.is_running and self.is_active and markdown.is_attached:
            await markdown.update(content)

    @on(Button.Pressed, "#help-close")
    def action_close(self) -> None:
        self.dismiss()
