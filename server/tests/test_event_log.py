import asyncio

from negotiator.event_log import EventLog


async def take(stream, count: int) -> list:
    return [await asyncio.wait_for(anext(stream), timeout=2) for _ in range(count)]


def test_a_reader_gets_everything_from_the_start_and_then_what_comes_next():
    async def scenario() -> list:
        log = EventLog[str]()
        log.append("a")
        stream = log.stream()
        first = await take(stream, 1)
        waiting = asyncio.create_task(take(stream, 2))
        await asyncio.sleep(0.01)
        log.append("b")
        log.append("c")
        return first + await waiting

    assert asyncio.run(scenario()) == ["a", "b", "c"]


def test_every_reader_gets_its_own_replay():
    async def scenario() -> tuple:
        log = EventLog[int]()
        for number in range(3):
            log.append(number)
        return await take(log.stream(), 3), await take(log.stream(), 3)

    assert asyncio.run(scenario()) == ([0, 1, 2], [0, 1, 2])


def test_the_stream_ends_after_the_last_event():
    async def scenario() -> list:
        log = EventLog[str]()
        for item in ("a", "end", "ignored"):
            log.append(item)
        return [item async for item in log.stream(is_last=lambda item: item == "end")]

    assert asyncio.run(scenario()) == ["a", "end"]


def test_clearing_forgets_the_past_but_keeps_readers_going():
    async def scenario() -> list:
        log = EventLog[str]()
        log.append("old")
        stream = log.stream()
        seen = await take(stream, 1)
        log.clear()
        log.append("new")
        return seen + await take(stream, 1) + [log.snapshot()]

    assert asyncio.run(scenario()) == ["old", "new", ["new"]]
