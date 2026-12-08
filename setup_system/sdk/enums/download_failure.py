from __future__ import annotations

from enum import StrEnum


class DownloadFailure(StrEnum):
    URL = "url"
    HTTP = "http"
    NETWORK = "network"
    TLS = "tls"
    DNS = "dns"
    TIMEOUT = "timeout"
    SIZE = "size"
    DIGEST = "digest"
