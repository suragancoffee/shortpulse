import asyncio
from collections import defaultdict


class EventBroadcaster:
    """Fan-out of click events to each owner's open SSE connections. Must be used from the event loop thread.

    shortcut: in-process only; with several API instances publish via Redis Pub/Sub instead.
    """

    def __init__(self, queue_size: int = 100):
        self._subs: dict[int, set[asyncio.Queue]] = defaultdict(set)
        self._queue_size = queue_size

    def subscribe(self, user_id: int) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(self._queue_size)
        self._subs[user_id].add(q)
        return q

    def unsubscribe(self, user_id: int, q: asyncio.Queue) -> None:
        self._subs[user_id].discard(q)
        if not self._subs[user_id]:
            del self._subs[user_id]

    def publish(self, user_id: int, event: dict) -> None:
        for q in list(self._subs.get(user_id, ())):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass  # slow consumer: drop rather than block the redirect pipeline

    @property
    def subscriber_count(self) -> int:
        return sum(len(s) for s in self._subs.values())


broadcaster = EventBroadcaster()
