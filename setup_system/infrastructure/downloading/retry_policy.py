"""Retry transient reads within a configured attempts and delay budget."""

from __future__ import annotations

from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx
from tenacity import AsyncRetrying, RetryCallState, retry_if_exception, stop_after_attempt

from setup_system.configuration.download_settings import DownloadSettings

_RETRYABLE_STATUS = frozenset({408, 429, 502, 503, 504})


def _retryable(error: BaseException) -> bool:
    if isinstance(error, httpx.HTTPStatusError):
        return error.response.status_code in _RETRYABLE_STATUS
    return isinstance(error, (httpx.TimeoutException, httpx.ReadError, httpx.RemoteProtocolError))


def _retry_after(error: BaseException | None) -> float | None:
    if not isinstance(error, httpx.HTTPStatusError):
        return None
    raw = error.response.headers.get("retry-after")
    if raw is None:
        return None
    try:
        if raw.isdecimal():
            return float(raw)
        start = parsedate_to_datetime(raw)
        if start.tzinfo is None:
            start = start.replace(tzinfo=UTC)
        return max(0.0, (start - datetime.now(UTC)).total_seconds())
    except (ValueError, OverflowError):
        return None


class RetryPolicy:
    def __init__(self, settings: DownloadSettings) -> None:
        self.settings = settings

    def _wait(self, state: RetryCallState) -> float:
        delay = _retry_after(state.outcome.exception() if state.outcome else None)
        if delay is None:
            delay = self.settings.retry_delay * 2.0 ** min(state.attempt_number - 1, 100)
        return min(delay, self.settings.max_retry_delay)

    def attempts(self) -> AsyncRetrying:
        return AsyncRetrying(
            stop=stop_after_attempt(self.settings.max_attempts),
            wait=self._wait,
            retry=retry_if_exception(_retryable),
            reraise=True,
        )
