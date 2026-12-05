from collections import defaultdict
from collections.abc import Awaitable, Callable
from typing import Any

Handler = Callable[[dict[str, Any]], Awaitable[None]]


class EventBus:
    """Minimal in-process pub/sub bus.

    The extension point of the modular monolith: a new feature is a module that
    subscribes to existing events (e.g. a future recommendations module
    subscribing to ``completion.logged``). Handlers receive plain payloads and
    open their own sessions; they must not leak ORM objects across boundaries.
    """

    def __init__(self) -> None:
        self._handlers: dict[str, list[Handler]] = defaultdict(list)

    def subscribe(self, event: str, handler: Handler) -> None:
        self._handlers[event].append(handler)

    async def publish(self, event: str, payload: dict[str, Any]) -> None:
        for handler in self._handlers[event]:
            await handler(payload)


bus = EventBus()
