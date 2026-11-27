"""The demo's mutable state, and the one-tap reset back to the initial situation."""

from collections.abc import Callable

from negotiator.events import Listener, Reset
from negotiator.market import Market


class DemoState:
    def __init__(self, build_market: Callable[[], Market], listener: Listener) -> None:
        self._build_market = build_market
        self._listener = listener
        self.market = build_market()

    def reset(self) -> None:
        self.market = self._build_market()
        self._listener.on_event(Reset())
