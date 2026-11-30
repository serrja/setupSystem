"""Index wrapped diagnostic rows on demand without retaining the full text in memory."""

from collections.abc import Iterable
from struct import Struct
from tempfile import SpooledTemporaryFile

from rich.cells import chop_cells

_OFFSET = Struct("!Q")
_MEMORY_BYTES = 64 * 1024


class WrappedRows:
    """Store each screen row's byte offset, preserving original newline characters."""

    def __init__(self) -> None:
        self.data = SpooledTemporaryFile[bytes](max_size=_MEMORY_BYTES)
        self.offsets = SpooledTemporaryFile[bytes](max_size=_MEMORY_BYTES)
        self.count = 0

    def close(self) -> None:
        self.data.close()
        self.offsets.close()

    def rebuild(self, blocks: Iterable[str], width: int) -> None:
        for file in (self.data, self.offsets):
            file.seek(0)
            file.truncate()
        self.count = 0

        def put(text: str) -> None:
            self.offsets.write(_OFFSET.pack(self.data.tell()))
            self.data.write(text.encode())
            self.count += 1

        pending = ""
        for block in blocks:
            for pos in range(0, len(block), _MEMORY_BYTES):
                for i, part in enumerate(block[pos : pos + _MEMORY_BYTES].split("\n")):
                    if i:
                        put(pending + "\n")
                        pending = ""
                    if part:
                        rows = chop_cells((pending + part).expandtabs(4), width)
                        if rows:
                            for row in rows[:-1]:
                                put(row)
                            pending = rows[-1]
                            if len(pending) > _MEMORY_BYTES:
                                put(pending)
                                pending = ""
        if pending:
            put(pending)
        self.offsets.write(_OFFSET.pack(self.data.tell()))

    def at(self, index: int) -> str:
        if not 0 <= index < self.count:
            return ""
        self.offsets.seek(index * _OFFSET.size)
        begin, end = _OFFSET.iter_unpack(self.offsets.read(2 * _OFFSET.size))
        self.data.seek(begin[0])
        return self.data.read(end[0] - begin[0]).decode()
