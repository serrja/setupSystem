"""Strip terminal controls and credentials before writing diagnostic bytes."""

from __future__ import annotations

import codecs
import re
from collections.abc import Iterable, Mapping, Sequence

REDACTED = "[REDACTED]"
_SECRET_KEY = re.compile(
    r"(?i)(?:passw(?:or)?d|passwd|token|secret|api[-_]?key|authorization|credential|private[-_]?key)"
)
_KEY_SOURCE = _SECRET_KEY.pattern.removeprefix("(?i)")
_START = (
    r"(?P<pem>-----BEGIN (?:[A-Z0-9-]+ )*PRIVATE KEY-----)"
    r"|(?P<url>(?:https?|ssh|ftp)://)"
    rf"|(?P<option>--[\w-]*{_KEY_SOURCE}[\w-]*)"
    r"|(?P<header_key>(?:proxy-)?authorization)"
    rf"|(?P<value_key>{_KEY_SOURCE})"
    r"|(?P<token>(?:gh[pousr]_|github_pat_|sk-(?:proj-)?)[A-Za-z0-9_-])"
)
_URL_END = re.compile(r"""[\s<>"']""")
_SECRET_END = re.compile(r"""[\s,;&}\]]""")
_PEM_END = re.compile(r"-----END (?:[A-Z0-9-]+ )*PRIVATE KEY-----")
_NORMAL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_URL_BOUND = 16384


def secret_values(values: object) -> tuple[str, ...]:
    found: set[str] = set()

    def visit(value: object, sensitive: bool) -> None:
        if isinstance(value, Mapping):
            for key, item in value.items():
                visit(item, sensitive or bool(_SECRET_KEY.search(str(key))))
        elif isinstance(value, (list, tuple)):
            for item in value:
                visit(item, sensitive)
        elif sensitive and isinstance(value, str) and value:
            found.add(value)

    visit(values, False)
    return tuple(found)


def arguments(argv: Sequence[str]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    secrets: list[str] = []
    safe: list[str] = []
    pending = False
    for value in argv:
        if pending:
            secrets.append(value)
            safe.append(REDACTED)
            pending = False
        elif value.startswith("-") and _SECRET_KEY.search(value.partition("=")[0]):
            flag, equal, secret = value.partition("=")
            safe.append(flag + equal + (REDACTED if equal else ""))
            if equal and secret:
                secrets.append(secret)
            pending = not equal
        else:
            safe.append(value)
    return tuple(clean(value, secrets) for value in safe), tuple(secrets)


class StreamSanitizer:
    """Keep token and terminal parser state across reads, including UTF-8 splits."""

    def __init__(self, secrets: Iterable[str] = ()) -> None:
        known = sorted({s for s in secrets if s}, key=len, reverse=True)
        patterns = "|".join(re.escape(s) for s in known)
        self.known = re.compile(patterns) if patterns else None
        self.escaped = False
        self.start = re.compile(
            (f"(?P<known>{patterns})|" if patterns else "") + _START,
            re.IGNORECASE,
        )
        self.overlap = max(256, max(map(len, known), default=0))
        self.decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self.pending = ""
        self.control = ""
        self.state = "text"

    def _controls(self, text: str) -> str:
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

    def feed(self, chunk: bytes, *, final: bool = False) -> str:
        self.pending += self._controls(self.decoder.decode(chunk, final=final))
        out: list[str] = []
        while self.pending:
            if self.state == "text":
                limit = len(self.pending) if final else max(0, len(self.pending) - self.overlap)
                match = self.start.search(self.pending)
                if not match or match.start() >= limit:
                    out.append(self.pending[:limit])
                    self.pending = self.pending[limit:]
                    break
                out.append(self.pending[: match.start()])
                self.pending = self.pending[match.end() :]
                kind = match.lastgroup
                if kind in {"known", "pem", "token"}:
                    out.append(REDACTED)
                    self.state = {"pem": "pem", "token": "unquoted"}.get(kind, "text")
                else:
                    out.append(match.group())
                    self.state = kind or "text"
            elif self.state == "pem":
                end = _PEM_END.search(self.pending)
                if not end:
                    self.pending = self.pending[-self.overlap :] if not final else ""
                    break
                self.pending = self.pending[end.end() :]
                self.state = "text"
            elif self.state == "url":
                end = _URL_END.search(self.pending)
                if end or final:
                    cut = end.start() if end else len(self.pending)
                    url = self.pending[:cut]
                    base, query, _ = url.partition("?")
                    authority, slash, path = base.partition("/")
                    if "@" in authority:
                        authority = REDACTED + "@" + authority.rsplit("@", 1)[1]
                    sanitized = authority + slash + path + ("?" + REDACTED if query else "")
                    out.append(self.known.sub(REDACTED, sanitized) if self.known else sanitized)
                    self.pending = self.pending[cut:]
                    self.state = "text"
                elif len(self.pending) > _URL_BOUND:
                    out.append(REDACTED)
                    self.state = "url_skip"
                else:
                    break
            elif self.state in {"header_key", "value_key", "option"}:
                match = re.match(r"""["' \t]*""", self.pending)
                assert match is not None
                spacing = match.group()
                out.append(spacing)
                self.pending = self.pending[len(spacing) :]
                if self.state == "option" and spacing:
                    self.state = "value"
                elif not self.pending:
                    break
                elif self.pending[0] in ":=":
                    out.append(self.pending[0])
                    self.pending = self.pending[1:]
                    self.state = "header" if self.state == "header_key" else "value"
                else:
                    self.state = "text"
            elif self.state == "value":
                stripped = self.pending.lstrip(" \t")
                if not stripped:
                    self.pending = ""
                    break
                if REDACTED.startswith(stripped) and len(stripped) < len(REDACTED) and not final:
                    self.pending = stripped
                    break
                if stripped.startswith(REDACTED):
                    out.append(REDACTED)
                    self.pending = stripped[len(REDACTED) :]
                    self.state = "unquoted"
                    continue
                quote = stripped[0] if stripped[0] in "\"'" else ""
                out.append(REDACTED)
                self.state = quote or "unquoted"
                self.pending = stripped[len(quote) :]
            else:
                if self.state in {"header", "url_skip", "unquoted"}:
                    if self.state == "header":
                        out.append(REDACTED)
                        self.state = "header_body"
                    pattern = _URL_END if self.state == "url_skip" else _SECRET_END
                else:
                    pattern = _SECRET_END
                if self.state == "header_body":
                    cut = self.pending.find("\n")
                elif self.state in {"'", '"'}:
                    cut = -1
                    for i, ch in enumerate(self.pending):
                        if ch == self.state and not self.escaped:
                            cut = i
                            break
                        self.escaped = ch == "\\" and not self.escaped
                else:
                    match = pattern.search(self.pending)
                    cut = match.start() if match else -1
                if cut < 0:
                    self.pending = ""
                    break
                self.pending = self.pending[cut + (self.state in {"'", '"'}) :]
                self.state = "text"
        return "".join(out)


def clean(value: str, secrets: Iterable[str] = ()) -> str:
    sanitizer = StreamSanitizer(secrets)
    return sanitizer.feed(value.encode("utf-8", "replace"), final=True)
