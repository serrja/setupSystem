"""Read the current account's picker-visible models over the official stdio API."""

from __future__ import annotations

import json
from pathlib import Path

import anyio
from anyio.streams.buffered import BufferedByteReceiveStream
from pydantic import BaseModel, Field
from setup_plugin_linux.posix.environment import session_environment
from setup_plugin_linux.posix.stdio import stdio_session

from setup_system.sdk.processes import ThreadIO


class Effort(BaseModel):
    reasoning_effort: str = Field(max_length=64, alias="reasoningEffort")


class Model(BaseModel):
    model: str = Field(max_length=160)
    efforts: list[Effort] = Field(max_length=32, alias="supportedReasoningEfforts")


class Page(BaseModel):
    data: list[Model] = Field(max_length=100)
    next_cursor: str | None = Field(default=None, alias="nextCursor")


async def models(io: ThreadIO, executable: Path) -> dict[str, list[str]] | None:
    async def reply(reader: BufferedByteReceiveStream, number: int) -> Page | None:
        for _ in range(64):
            line = await reader.receive_until(b"\n", 262144)
            data = json.loads(line)
            if data.get("id") == number:
                if "error" in data:
                    failure = data["error"]
                    message = failure.get("message") if isinstance(failure, dict) else failure
                    raise ValueError(f"Codex model query failed: {message}")
                if number == 1:
                    return None
                return Page.model_validate(data["result"])
        raise ValueError("Incomplete Codex capability reply")

    async with stdio_session(
        (str(executable), "app-server", "--listen", "stdio://"),
        cwd=io.environment.user_paths.home,
        env=session_environment(()),
        timeout=min(io.timeout, 10),
    ) as process:
        assert process.stdin is not None and process.stdout is not None
        reader = BufferedByteReceiveStream(process.stdout)
        await process.stdin.send(
            b'{"id":1,"method":"initialize","params":{"clientInfo":{"name":"setup-system","version":"1"}}}\n'
        )
        await reply(reader, 1)
        await process.stdin.send(b'{"method":"initialized","params":{}}\n')
        result: dict[str, list[str]] = {}
        cursor = None
        for number in range(2, 102):
            params = {"limit": 100, "includeHidden": False, "cursor": cursor}
            await process.stdin.send(
                (
                    json.dumps(
                        {
                            "id": number,
                            "method": "model/list",
                            "params": params,
                        }
                    )
                    + "\n"
                ).encode()
            )
            page = await reply(reader, number)
            if page is None:
                raise ValueError("The model list reply is missing")
            result.update(
                (model.model, [effort.reasoning_effort for effort in model.efforts])
                for model in page.data
            )
            if page.next_cursor is None:
                break
            if page.next_cursor == cursor:
                raise ValueError("The model catalog repeated its cursor")
            cursor = page.next_cursor
        else:
            raise ValueError("The model catalog exceeded the review limit")
        await process.stdin.aclose()
        with anyio.move_on_after(0.5):
            await process.wait()
        return result or None
