"""Значение из Keitaro в памяти с TTL: общий кэш для списка офферов и справочников.

Ошибка загрузки не запоминается. Замок не даёт двум одновременным запросам сходить дважды.
"""

import threading
import time
from collections.abc import Callable


class Cached[T]:
    def __init__(self, ttl: float, load: Callable[[], T]):
        self._ttl = ttl
        self._load = load
        self._value: T | None = None
        self._expires_at: float | None = None
        self._lock = threading.Lock()

    def get(self, usable: Callable[[T], bool] | None = None) -> T:
        """usable — дополнительная проверка: не годится сохранённое значение — перечитываем."""
        with self._lock:
            now = time.monotonic()
            if (
                self._expires_at is None
                or now >= self._expires_at
                or (usable is not None and not usable(self._value))
            ):
                self._value = self._load()
                self._expires_at = now + self._ttl
            return self._value
