"""Small TTL/LRU cache for repeated inline-completion prefixes.

This is not the model's internal KV cache; it is a response cache keyed by the
full prefix/suffix, file, workspace revision and model. It removes duplicate
model calls while the user pauses on the same prefix.
"""
from __future__ import annotations

import threading
import time
from collections import OrderedDict
from copy import deepcopy


class CompletionCache:
    def __init__(self, ttl_seconds: float = 120.0, max_items: int = 64) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_items = max_items
        self._items: OrderedDict[str, tuple[float, dict]] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: str) -> dict | None:
        now = time.monotonic()
        with self._lock:
            item = self._items.get(key)
            if not item:
                return None
            created, value = item
            if now - created > self.ttl_seconds:
                self._items.pop(key, None)
                return None
            self._items.move_to_end(key)
            return deepcopy(value)

    def set(self, key: str, value: dict) -> None:
        with self._lock:
            self._items[key] = (time.monotonic(), deepcopy(value))
            self._items.move_to_end(key)
            while len(self._items) > self.max_items:
                self._items.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def info(self) -> dict:
        with self._lock:
            return {
                "items": len(self._items),
                "ttl_seconds": self.ttl_seconds,
                "max_items": self.max_items,
            }
