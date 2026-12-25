"""Small TTL/LRU cache for inline completions.

Besides the exact prefix/suffix cache, this module keeps enough context to
reuse a previous completion when the user types through the predicted prefix.
That patch reuse avoids a new FIM request for every keystroke while the user is
still typing text the model already predicted.  It is deliberately limited to
short, matching prefix extensions in the same file/suffix/model/index context.
"""
from __future__ import annotations

import threading
import time
from collections import OrderedDict
from copy import deepcopy
from dataclasses import dataclass


@dataclass
class CachedCompletion:
    prefix: str
    suffix: str
    context: str
    created: float
    value: dict


class CompletionCache:
    def __init__(self, ttl_seconds: float = 120.0, max_items: int = 64) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_items = max_items
        self._items: OrderedDict[str, CachedCompletion] = OrderedDict()
        self._lock = threading.Lock()
        self._patch_hits = 0

    def get(self, key: str) -> dict | None:
        now = time.monotonic()
        with self._lock:
            item = self._items.get(key)
            if not item:
                return None
            if now - item.created > self.ttl_seconds:
                self._items.pop(key, None)
                return None
            self._items.move_to_end(key)
            return deepcopy(item.value)

    def set(
        self,
        key: str,
        value: dict,
        *,
        prefix: str = "",
        suffix: str = "",
        context: str = "",
    ) -> None:
        with self._lock:
            self._items[key] = CachedCompletion(
                prefix=prefix,
                suffix=suffix,
                context=context,
                created=time.monotonic(),
                value=deepcopy(value),
            )
            self._items.move_to_end(key)
            while len(self._items) > self.max_items:
                self._items.popitem(last=False)

    def get_patch(
        self,
        prefix: str,
        suffix: str,
        context: str,
        max_typed: int = 8,
    ) -> dict | None:
        """Reuse a completion when the new prefix extends it by typed text.

        The user must have typed a short prefix of the cached completion.  We
        return only the untyped remainder.  The suffix, file/model/index context
        and TTL must still match.  If several entries match, the closest base
        prefix wins.
        """
        now = time.monotonic()
        with self._lock:
            best: CachedCompletion | None = None
            typed = ""
            for item in self._items.values():
                if item.context != context or item.suffix != suffix:
                    continue
                if now - item.created > self.ttl_seconds:
                    continue
                if not prefix.startswith(item.prefix):
                    continue
                candidate = prefix[len(item.prefix) :]
                if not candidate or len(candidate) > max_typed or "\n" in candidate or "\r" in candidate:
                    continue
                completion = str(item.value.get("completion") or "")
                if not completion.startswith(candidate):
                    continue
                if best is None or len(item.prefix) > len(best.prefix):
                    best = item
                    typed = candidate
            if best is None:
                return None
            result = deepcopy(best.value)
            result["completion"] = str(result.get("completion") or "")[len(typed) :]
            result["cache_hit"] = True
            result["patch_cache"] = True
            self._patch_hits += 1
            return result

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
            self._patch_hits = 0

    def info(self) -> dict:
        with self._lock:
            return {
                "items": len(self._items),
                "ttl_seconds": self.ttl_seconds,
                "max_items": self.max_items,
                "patch_hits": self._patch_hits,
            }
