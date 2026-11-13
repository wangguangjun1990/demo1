import asyncio
from collections.abc import AsyncIterator

import pytest

from app.agent import AgentSignal
from app.main import _with_heartbeats


async def test_heartbeat_does_not_cancel_pending_signal() -> None:
    async def signals() -> AsyncIterator[AgentSignal]:
        await asyncio.sleep(0.02)
        yield AgentSignal("text_delta", {"content": "done"})

    received = []
    async for signal in _with_heartbeats(signals(), interval_seconds=0.001):
        received.append(signal)
    assert any(signal is None for signal in received)
    assert received[-1] == AgentSignal("text_delta", {"content": "done"})


async def test_cancelling_heartbeat_wrapper_closes_source() -> None:
    closed = asyncio.Event()

    async def signals() -> AsyncIterator[AgentSignal]:
        try:
            await asyncio.sleep(10)
            yield AgentSignal("text_delta", {"content": "late"})
        finally:
            closed.set()

    async def consume() -> None:
        async for _ in _with_heartbeats(signals(), interval_seconds=0.001):
            await asyncio.sleep(0)

    task = asyncio.create_task(consume())
    await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await asyncio.wait_for(closed.wait(), timeout=1)
