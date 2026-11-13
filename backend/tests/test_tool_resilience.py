import asyncio
from datetime import UTC, datetime

import pytest

from app.agent import ToolExecutionError, ToolExecutionPolicy, ToolRouter
from app.amap import AmapMcpError, DemoAmapMcp
from app.weather import DemoWeatherProvider, WeatherRequest, WeatherResult, WeatherTool


class FlakyAmap(DemoAmapMcp):
    def __init__(self) -> None:
        self.attempts = 0

    async def call(self, name: str, arguments: dict[str, object]) -> dict[str, object]:
        self.attempts += 1
        if self.attempts == 1:
            raise AmapMcpError("temporary failure")
        return await super().call(name, arguments)


class SlowWeatherProvider:
    def __init__(self) -> None:
        self.started = asyncio.Event()

    async def forecast(self, request: WeatherRequest) -> WeatherResult:
        self.started.set()
        await asyncio.sleep(10)
        return WeatherResult(
            location=request.location,
            forecast_date=request.forecast_date,
            condition="晴",
            temperature_min_c=10,
            temperature_max_c=20,
            precipitation_probability_percent=0,
            wind_speed_max_kmh=5,
            source="test",
            retrieved_at=datetime.now(UTC),
        )


async def test_router_retries_transient_read_only_provider_failure() -> None:
    amap = FlakyAmap()
    router = ToolRouter(
        WeatherTool(DemoWeatherProvider()),
        amap,
        policy=ToolExecutionPolicy(max_attempts=2, retry_delay_seconds=0),
    )
    await router.initialize()
    result = await router.invoke_with_metadata(
        "maps_geo", {"address": "西湖", "city": "杭州"}
    )
    assert result.attempts == 2
    assert amap.attempts == 2


async def test_router_timeout_is_bounded_and_normalized() -> None:
    router = ToolRouter(
        WeatherTool(SlowWeatherProvider()),
        DemoAmapMcp(),
        policy=ToolExecutionPolicy(timeout_seconds=0.001, max_attempts=1),
    )
    await router.initialize()
    with pytest.raises(ToolExecutionError) as error:
        await router.invoke(
            "query_weather", {"location": "杭州", "forecast_date": "2026-11-12"}
        )
    assert error.value.code == "timeout"
    assert error.value.attempts == 1


async def test_router_propagates_cancellation_without_retry() -> None:
    provider = SlowWeatherProvider()
    router = ToolRouter(
        WeatherTool(provider),
        DemoAmapMcp(),
        policy=ToolExecutionPolicy(timeout_seconds=20, max_attempts=3),
    )
    await router.initialize()
    task = asyncio.create_task(
        router.invoke("query_weather", {"location": "杭州", "forecast_date": "2026-11-12"})
    )
    await provider.started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
