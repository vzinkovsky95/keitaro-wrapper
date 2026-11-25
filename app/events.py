"""Рассылка событий открытым вкладкам (Server-Sent Events).

Каждая вкладка — своя очередь в памяти процесса; базу поток событий не трогает и сессию не
держит. Событие может прийти из обычного (синхронного) обработчика, то есть из другого потока,
поэтому в очередь оно кладётся через call_soon_threadsafe. Работает в пределах одного процесса
приложения (uvicorn у нас один).
"""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

# Через столько миллисекунд браузер сам переподключается после обрыва.
RETRY_MS = 3000
# Сколько непрочитанных событий держим на вкладку: дальше лишние отбрасываются — вкладка всё
# равно перечитывает состояние целиком.
_QUEUE_SIZE = 100


class EventBroker:
    def __init__(self) -> None:
        self._subscribers: dict[asyncio.Queue, asyncio.AbstractEventLoop] = {}

    @property
    def subscribers(self) -> int:
        return len(self._subscribers)

    def publish(self, event: dict[str, Any]) -> None:
        for queue, loop in list(self._subscribers.items()):
            loop.call_soon_threadsafe(_put, queue, event)

    async def stream(self, keepalive: float) -> AsyncIterator[str]:
        """Бесконечный поток в формате SSE; закрыли соединение — подписка снимается."""
        queue: asyncio.Queue = asyncio.Queue(_QUEUE_SIZE)
        self._subscribers[queue] = asyncio.get_running_loop()
        try:
            yield f"retry: {RETRY_MS}\n\n"
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), keepalive)
                except TimeoutError:
                    yield ": keepalive\n\n"
                else:
                    yield f"data: {json.dumps(event)}\n\n"
        finally:
            del self._subscribers[queue]


def _put(queue: asyncio.Queue, event: dict[str, Any]) -> None:
    if not queue.full():
        queue.put_nowait(event)


broker = EventBroker()
