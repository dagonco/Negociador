"""A goal the holder asked for, and the live log of what the agent does about it."""

import asyncio
import logging
from contextlib import aclosing
from itertools import count

from negotiator.agent.events import parse_opencode_line
from negotiator.agent.prompt import build_prompt
from negotiator.agent.runner import AgentRunner
from negotiator.event_log import EventLog
from negotiator.events import AgentFailure, AgentStep, Listener, NegotiationStarted, ProposalMade, Unclear
from negotiator.protocol import NegotiationKind, Proposal
from negotiator.wishes import Wishes

log = logging.getLogger(__name__)

AGENT_TIMEOUT_SECONDS = 150

# What the phone sees: the wishes being negotiated, the steps, and how it ends.
RunEvent = NegotiationStarted | AgentStep | ProposalMade | AgentFailure | Unclear


class GoalAlreadyRunning(Exception):
    pass


class ServiceAlreadyFixed(Exception):
    """A text goal is about one service, the one of the first `request_offers`; the agent asked for another."""

    def __init__(self, fixed: NegotiationKind, asked: NegotiationKind) -> None:
        super().__init__(fixed, asked)
        self.fixed = fixed
        self.asked = asked


def is_final(event: RunEvent) -> bool:
    return isinstance(event, ProposalMade | AgentFailure | Unclear)


class GoalRun:
    """One negotiation the agent runs for the holder, as a form (the wishes are final) or as free text, where the
    agent chooses the service and translates the sentence into wishes."""

    def __init__(
        self, run_id: str, service: NegotiationKind | None, wishes: Wishes | None, text: str | None = None
    ) -> None:
        self.id = run_id
        self.service = service  # in text mode None until the agent has asked for offers
        self.wishes = wishes  # in text mode None until then too
        self.text = text
        self.understood = text is None
        self.events: EventLog[RunEvent] = EventLog()
        self.finished = False

    @property
    def is_form(self) -> bool:
        return self.text is None

    def publish(self, event: RunEvent) -> bool:
        """False when the run was already over: nothing happens after the proposal or the failure."""
        if self.finished:
            return False
        self.finished = is_final(event)
        self.events.append(event)
        return True


class GoalService:
    """Runs one goal at a time, so the agent's proposal always belongs to the current run."""

    def __init__(
        self, runner: AgentRunner, listener: Listener, holder: str, timeout_seconds: float = AGENT_TIMEOUT_SECONDS
    ) -> None:
        self._runner = runner
        self._listener = listener
        self._holder = holder
        self._timeout_seconds = timeout_seconds
        self._runs: dict[str, GoalRun] = {}
        self._current: GoalRun | None = None
        self._task: asyncio.Task | None = None
        self._ids = count(1)

    def start_form(self, service: NegotiationKind, wishes: Wishes) -> GoalRun:
        """The holder's wishes are final and the service is the one of the form."""
        run = self._new_run(service, wishes, None)
        self._emit(run, self._negotiation_started(run))
        return self._launch(run)

    def start_text(self, text: str) -> GoalRun:
        """The agent chooses the service and translates the sentence."""
        run = self._new_run(None, None, text)
        # The phone waits for the understood wishes; the dashboard shows the sentence right away.
        self._listener.on_event(self._negotiation_started(run))
        return self._launch(run)

    def _new_run(self, service: NegotiationKind | None, wishes: Wishes | None, text: str | None) -> GoalRun:
        if self._current is not None and not self._current.finished:
            raise GoalAlreadyRunning(self._current.id)
        run = GoalRun(f"g-{next(self._ids)}", service, wishes, text)
        self._runs[run.id] = run
        self._current = run
        return run

    def _launch(self, run: GoalRun) -> GoalRun:
        self._task = asyncio.create_task(self._drive(run))
        return run

    def get(self, run_id: str) -> GoalRun | None:
        return self._runs.get(run_id)

    @property
    def mandate(self) -> GoalRun | None:
        """The run the holder filled a form for: its wishes are final and its service is the only one to negotiate."""
        run = self._current
        return run if run is not None and run.is_form and not run.finished else None

    @property
    def fixed_service(self) -> NegotiationKind | None:
        """The service of the running text goal once its first `request_offers` chose it; None before that."""
        run = self._current
        return run.service if run is not None and not run.is_form and not run.finished else None

    def wishes_understood(self, service: NegotiationKind, wishes: Wishes) -> None:
        """Text mode: the agent chose the service and translated the sentence. The phone and the dashboard show
        what it understood. The first call fixes the service of the goal: later calls may adjust the wishes of
        that service, not change it (ServiceAlreadyFixed)."""
        run = self._current
        if run is None or run.is_form or run.finished:
            return
        if run.service is not None and run.service is not service:
            raise ServiceAlreadyFixed(run.service, service)
        if run.understood and run.service is service and run.wishes == wishes:
            return
        run.service, run.wishes, run.understood = service, wishes, True
        self._emit(run, self._negotiation_started(run))

    def publish_proposal(self, proposal: Proposal) -> None:
        """The market already told the dashboard; this tells the phone."""
        if self._current is not None:
            self._current.publish(ProposalMade(proposal))

    def reset(self) -> None:
        if self._task is not None:
            self._task.cancel()
        self._runs.clear()
        self._current = None
        self._task = None

    def _negotiation_started(self, run: GoalRun) -> NegotiationStarted:
        return NegotiationStarted(
            service=run.service,
            holder=self._holder,
            source="form" if run.is_form else "text",
            text=run.text,
            wishes=run.wishes,
            summary=run.wishes.summary() if run.wishes is not None else None,
        )

    def _emit(self, run: GoalRun, event: RunEvent) -> None:
        if run.publish(event):
            self._listener.on_event(event)

    async def _drive(self, run: GoalRun) -> None:
        prompt = build_prompt(run)
        try:
            async with asyncio.timeout(self._timeout_seconds), aclosing(self._runner.run(prompt)) as lines:
                async for line in lines:
                    event = parse_opencode_line(line)
                    if event is not None:
                        self._emit(run, event)
                    if run.finished:
                        break
        except TimeoutError:
            log.warning("Goal %s timed out", run.id)
        except Exception:
            log.exception("Goal %s crashed", run.id)
        else:
            if not run.understood:
                # A normal end without ever asking for offers: the sentence named no service, or two.
                self._emit(run, Unclear())
        # No-op when a proposal, an unclear sentence or an error already closed the run.
        self._emit(run, AgentFailure())
