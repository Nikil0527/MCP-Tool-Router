"""ttl cache for tool call results"""

from __future__ import annotations

import time
from typing import Any, Hashable


class TTLCache:
    def __init__(self) -> None:
        self._entries: dict[Hashable, tuple[float, Any]] = {}

    def get(self, key: Hashable) -> Any | None:
        entry = self._entries.get(key)
        if entry is None:
            return None
        expires, value = entry
        if time.monotonic() >= expires:
            del self._entries[key]
            return None
        return value

    def set(self, key: Hashable, value: Any, ttl: float) -> None:
        self._entries[key] = (time.monotonic() + ttl, value)
