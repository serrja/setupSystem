from __future__ import annotations

from enum import StrEnum


class ProcessChannel(StrEnum):
    STDOUT = "stdout"
    STDERR = "stderr"
