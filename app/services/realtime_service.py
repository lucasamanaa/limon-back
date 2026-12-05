import asyncio
import json
from typing import Any, Dict, List, Tuple


class RealtimeEventBus:
    """Bus pub/sub en memoria para SSE (Server-Sent Events).
    Thread-safe: soporta publicar desde endpoints sync (def) y async (async def).
    """

    def __init__(self) -> None:
        self._admin_subs: List[Tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = []
        self._order_subs: Dict[str, List[Tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = {}

    def subscribe_admin(self) -> Tuple[asyncio.AbstractEventLoop, asyncio.Queue]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()
        entry = (loop, queue)
        self._admin_subs.append(entry)
        return entry

    def unsubscribe_admin(
        self, entry: Tuple[asyncio.AbstractEventLoop, asyncio.Queue]
    ) -> None:
        if entry in self._admin_subs:
            self._admin_subs.remove(entry)

    def subscribe_order(
        self, order_id: str
    ) -> Tuple[asyncio.AbstractEventLoop, asyncio.Queue]:
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()
        entry = (loop, queue)
        self._order_subs.setdefault(order_id, []).append(entry)
        return entry

    def unsubscribe_order(
        self, order_id: str, entry: Tuple[asyncio.AbstractEventLoop, asyncio.Queue]
    ) -> None:
        subs = self._order_subs.get(order_id)
        if subs and entry in subs:
            subs.remove(entry)
            if not subs:
                del self._order_subs[order_id]

    def _enqueue(
        self,
        subscribers: List[Tuple[asyncio.AbstractEventLoop, asyncio.Queue]],
        payload: Dict[str, Any],
    ) -> None:
        for loop, queue in list(subscribers):
            try:
                loop.call_soon_threadsafe(queue.put_nowait, payload)
            except RuntimeError:
                pass

    def publish_admin(self, event_type: str, data: Dict[str, Any]) -> None:
        payload = {"type": event_type, **data}
        self._enqueue(self._admin_subs, payload)

    def publish_order(
        self, order_id: str, event_type: str, data: Dict[str, Any]
    ) -> None:
        payload = {"type": event_type, "order_id": order_id, **data}
        subs = self._order_subs.get(order_id, [])
        self._enqueue(subs, payload)


def format_sse(payload: Dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


realtime_bus = RealtimeEventBus()