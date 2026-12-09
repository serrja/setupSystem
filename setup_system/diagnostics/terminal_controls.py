"""Strip terminal control sequences even when they cross read boundaries."""

from __future__ import annotations

import re

_NORMAL = re.compile(r"[\x00-\x1f\x7f-\x9f]")


class TerminalControls:
    def __init__(self) -> None:
        self.control = ""

    def clean(self, text: str) -> str:
        out: list[str] = []
        pos = 0
        while pos < len(text):
            if not self.control:
                match = _NORMAL.search(text, pos)
                if match is None:
                    out.append(text[pos:])
                    break
                out.append(text[pos : match.start()])
                pos = match.start()
            ch = text[pos]
            pos += 1
            if self.control == "escape":
                self.control = {
                    "[": "csi",
                    "]": "string",
                    "P": "string",
                    "^": "string",
                    "_": "string",
                }.get(ch, "")
            elif self.control == "csi":
                if "@" <= ch <= "~":
                    self.control = ""
            elif self.control in {"string", "string_escape"}:
                if ch in "\a\x9c" or (self.control == "string_escape" and ch == "\\"):
                    self.control = ""
                else:
                    self.control = "string_escape" if ch == "\x1b" else "string"
            elif ch == "\x1b":
                self.control = "escape"
            elif ch == "\x9b":
                self.control = "csi"
            elif ch in "\x90\x9d\x9e\x9f":
                self.control = "string"
            elif ch in "\n\t":
                out.append(ch)
        return "".join(out)
