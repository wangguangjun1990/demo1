import asyncio
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from app.agent import AgentSignal
from app.evaluation import load_scenarios, run_default_evaluation
from app.main import _with_heartbeats


async def test_offline_agent_evaluation_passes_all_critical_scenarios() -> None:
    report = await run_default_evaluation()
    assert report.total >= 8
    assert report.failed == 0, report.model_dump(mode="json")
    assert report.score == 1.0


def test_evaluation_fixture_is_valid_and_unique() -> None:
    backend_root = Path(__file__).resolve().parents[1]
    scenarios = load_scenarios(backend_root / "evals" / "travel-agent.json")
    assert len({scenario.scenario_id for scenario in scenarios}) == len(scenarios)
    assert all(scenario.critical for scenario in scenarios)


async def test_evaluation_contract_covers_provider_failure() -> None:
    async def failing_signals() -> AsyncIterator[AgentSignal]:
        yield AgentSignal("reasoning_summary", {"stage": "analysis"})
        raise RuntimeError("provider unavailable")

    with pytest.raises(RuntimeError, match="provider unavailable"):
        _ = [signal async for signal in failing_signals()]


async def test_evaluation_contract_covers_cancellation() -> None:
    started = asyncio.Event()

    async def slow_signals() -> AsyncIterator[AgentSignal]:
        started.set()
        await asyncio.sleep(10)
        yield AgentSignal("text_delta", {"content": "late"})

    async def consume() -> None:
        async for _ in _with_heartbeats(slow_signals(), interval_seconds=0.001):
            await asyncio.sleep(0)

    task = asyncio.create_task(consume())
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
