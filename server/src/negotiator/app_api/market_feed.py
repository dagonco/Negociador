"""The market feed for the dashboard: everything that happens, replayed from the last reset, never closed."""

from collections.abc import AsyncIterator

from negotiator.app_api.views import market_event_view
from negotiator.event_log import EventLog
from negotiator.events import MarketEvent, Reset


class MarketFeed:
    """A listener that keeps the rendered events since the last reset."""

    def __init__(self) -> None:
        self._log: EventLog[dict] = EventLog()
        self.on_event(Reset())

    def on_event(self, event: MarketEvent) -> None:
        if isinstance(event, Reset):
            self._log.clear()
        self._log.append(market_event_view(event))

    def snapshot(self) -> list[dict]:
        return self._log.snapshot()

    def stream(self) -> AsyncIterator[dict]:
        return self._log.stream()
