import json
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest
from openai import AsyncOpenAI

from app.agent import (
    AgentContext,
    LangGraphTravelAgent,
    LegacyOpenAITravelAgent,
    ToolRouter,
)
from app.amap import DemoAmapMcp
from app.memory import TravelPreference
from app.models import ChatMessage, VerifiedToolResult
from app.skills import Skill
from app.weather import DemoWeatherProvider, WeatherTool


class FakeResponseStream:
    def __init__(self, response: Any, deltas: list[str] | None = None) -> None:
        self._response = response
        self._deltas = deltas or []

    async def __aenter__(self) -> "FakeResponseStream":
        return self

    async def __aexit__(self, *_args: object) -> None:
        return None

    def __aiter__(self) -> AsyncIterator[Any]:
        async def events() -> AsyncIterator[Any]:
            for delta in self._deltas:
                yield SimpleNamespace(type="response.output_text.delta", delta=delta)

        return events()

    async def get_final_response(self) -> Any:
        return self._response


class FakeResponses:
    def __init__(self, streams: list[FakeResponseStream]) -> None:
        self._streams = iter(streams)
        self.calls: list[dict[str, Any]] = []

    def stream(self, **kwargs: Any) -> FakeResponseStream:
        self.calls.append(kwargs)
        return next(self._streams)


async def build_router() -> ToolRouter:
    router = ToolRouter(WeatherTool(DemoWeatherProvider()), DemoAmapMcp())
    await router.initialize()
    return router


def function_call_response(response_id: str = "response-1") -> Any:
    return SimpleNamespace(
        id=response_id,
        output=[
            SimpleNamespace(
                type="function_call",
                name="query_weather",
                arguments=json.dumps({"location": "杭州", "forecast_date": "2026-11-11"}),
                call_id=f"call-{response_id}",
            )
        ],
    )


def itinerary_call_response(response_id: str = "response-itinerary") -> Any:
    return SimpleNamespace(
        id=response_id,
        output=[
            SimpleNamespace(
                type="function_call",
                name="submit_itinerary",
                arguments=json.dumps(
                    {
                        "title": "杭州一日游",
                        "date": "2026-11-12",
                        "items": [
                            {
                                "time": "09:00",
                                "place": "西湖",
                                "transport_mode": "公共交通",
                                "estimated_duration": "30分钟",
                                "weather_note": "多云",
                                "map_url": "https://uri.amap.com/example",
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                call_id=f"call-{response_id}",
            )
        ],
    )


async def test_openai_agent_executes_tool_then_streams_final_text() -> None:
    responses = FakeResponses(
        [
            FakeResponseStream(function_call_response()),
            FakeResponseStream(
                SimpleNamespace(
                    id="response-2",
                    output=[],
                    usage=SimpleNamespace(input_tokens=120, output_tokens=18, total_tokens=138),
                ),
                ["天气", "良好"],
            ),
        ]
    )
    client = cast(AsyncOpenAI, SimpleNamespace(responses=responses))
    agent = LangGraphTravelAgent(
        client,
        await build_router(),
        Skill(name="trip-planner", instructions="test instructions"),
        "gpt-5.6-sol",
        3,
        current_date=lambda: date(2026, 11, 10),
    )
    signals = [signal async for signal in agent.stream("杭州天气", [])]
    assert [signal.kind for signal in signals] == [
        "reasoning_summary",
        "model_start",
        "model_result",
        "reasoning_summary",
        "tool_start",
        "tool_result",
        "reasoning_summary",
        "model_start",
        "text_delta",
        "text_delta",
        "model_result",
    ]
    model_starts = [signal for signal in signals if signal.kind == "model_start"]
    model_results = [signal for signal in signals if signal.kind == "model_result"]
    assert model_starts[0].payload["model"] == "gpt-5.6-sol"
    assert model_starts[0].payload["reasoning_effort"] == "high"
    assert model_starts[0].payload["available_tools"]
    assert model_results[0].payload["status"] == "tool_calls"
    assert model_results[0].payload["tool_calls"][0]["tool"] == "query_weather"
    assert model_results[1].payload["status"] == "completed"
    assert model_results[1].payload["output_text"] == "天气良好"
    assert model_results[1].payload["usage"] == {
        "input_tokens": 120,
        "output_tokens": 18,
        "total_tokens": 138,
    }
    tool_result = next(signal for signal in signals if signal.kind == "tool_result")
    assert tool_result.payload["success"] is True
    assert tool_result.payload["details"]["source"] == "Demo weather data"
    assert tool_result.payload["duration_ms"] >= 0
    assert responses.calls[0]["model"] == "gpt-5.6-sol"
    assert responses.calls[0]["reasoning"] == {"effort": "high"}
    assert "Current date: 2026-11-10" in responses.calls[0]["instructions"]
    assert "Current timezone: Asia/Shanghai" in responses.calls[0]["instructions"]
    assert "without asking the user to repeat it" in responses.calls[0]["instructions"]
    assert (
        "facts already stated in earlier assistant messages" in responses.calls[0]["instructions"]
    )
    assert responses.calls[1]["instructions"] == responses.calls[0]["instructions"]
    assert "previous_response_id" not in responses.calls[1]
    second_input = responses.calls[1]["input"]
    assert second_input[-2].type == "function_call"
    assert second_input[-1]["type"] == "function_call_output"


async def test_openai_agent_does_not_execute_rejected_tool() -> None:
    responses = FakeResponses(
        [
            FakeResponseStream(function_call_response()),
            FakeResponseStream(
                SimpleNamespace(
                    id="response-2",
                    output=[],
                    usage=SimpleNamespace(input_tokens=30, output_tokens=8, total_tokens=38),
                ),
                ["已取消查询"],
            ),
        ]
    )
    agent = LangGraphTravelAgent(
        cast(AsyncOpenAI, SimpleNamespace(responses=responses)),
        await build_router(),
        Skill(name="trip-planner", instructions="test instructions"),
        "gpt-5.6-sol",
        3,
    )

    async def reject_tool(
        _activity_id: str,
        _tool: str,
        _source: str,
        _arguments: dict[str, Any],
    ) -> bool:
        return False

    signals = [
        signal
        async for signal in agent.stream(
            "杭州天气",
            [],
            AgentContext(request_tool_approval=reject_tool),
        )
    ]

    assert any(signal.kind == "tool_approval" for signal in signals)
    assert not any(signal.kind == "tool_start" for signal in signals)
    result = next(signal for signal in signals if signal.kind == "tool_result")
    assert result.payload["rejected"] is True
    assert result.payload["details"]["error"] == "user_rejected"
    output = responses.calls[1]["input"][-1]
    assert json.loads(output["output"]) == {
        "success": False,
        "error": "user_rejected",
    }


async def test_openai_agent_reuses_matching_recent_tool_result() -> None:
    responses = FakeResponses(
        [
            FakeResponseStream(function_call_response()),
            FakeResponseStream(
                SimpleNamespace(
                    id="response-2",
                    output=[],
                    usage=SimpleNamespace(input_tokens=20, output_tokens=5, total_tokens=25),
                ),
                ["杭州更暖"],
            ),
        ]
    )
    agent = LangGraphTravelAgent(
        cast(AsyncOpenAI, SimpleNamespace(responses=responses)),
        await build_router(),
        Skill(name="trip-planner", instructions="test instructions"),
        "gpt-5.6-sol",
        3,
    )
    cached_result = {
        "location": "杭州",
        "forecast_date": "2026-11-11",
        "condition": "多云",
        "temperature_min_c": 10,
        "temperature_max_c": 18,
        "precipitation_probability_percent": 20,
        "wind_speed_max_kmh": 12,
        "source": "cached test data",
    }
    context = AgentContext(
        recent_tool_results=[
            VerifiedToolResult(
                tool="query_weather",
                arguments={"location": "杭州", "forecast_date": "2026-11-11"},
                result=cached_result,
                created_at=datetime.now(UTC),
            )
        ]
    )

    signals = [signal async for signal in agent.stream("哪个城市温度高", [], context)]

    assert any(signal.kind == "tool_reuse" for signal in signals)
    assert not any(signal.kind in {"tool_approval", "tool_start"} for signal in signals)
    reused_output = responses.calls[1]["input"][-1]
    assert json.loads(reused_output["output"])["result"] == cached_result
    assert "Recent Verified Tool Results" in responses.calls[0]["instructions"]
    assert "Do not call the same tool again" in responses.calls[0]["instructions"]


async def test_openai_agent_stops_at_iteration_limit() -> None:
    responses = FakeResponses(
        [FakeResponseStream(function_call_response(f"response-{index}")) for index in range(2)]
    )
    agent = LangGraphTravelAgent(
        cast(AsyncOpenAI, SimpleNamespace(responses=responses)),
        await build_router(),
        Skill(name="trip-planner", instructions="test instructions"),
        "gpt-5.6-sol",
        2,
    )
    with pytest.raises(RuntimeError, match="iteration limit"):
        _ = [
            signal async for signal in agent.stream("loop", [ChatMessage(role="user", content="x")])
        ]


async def test_openai_agent_injects_confirmed_preferences_as_controlled_context() -> None:
    responses = FakeResponses(
        [FakeResponseStream(SimpleNamespace(id="response-1", output=[]), ["已参考偏好"])]
    )
    agent = LangGraphTravelAgent(
        cast(AsyncOpenAI, SimpleNamespace(responses=responses)),
        await build_router(),
        Skill(name="trip-planner", instructions="test instructions"),
        "gpt-5.6-sol",
        2,
        current_date=lambda: date(2026, 11, 10),
    )
    now = datetime.now(UTC)
    context = AgentContext(
        profile_id="profile-a",
        preferences=[
            TravelPreference(
                profile_id="profile-a",
                key="travel_pace",
                label="旅行节奏",
                value="轻松",
                created_at=now,
                updated_at=now,
            )
        ],
    )
    signals = [signal async for signal in agent.stream("规划杭州行程", [], context)]
    assert signals[0].kind == "memory_context"
    assert signals[0].payload["preferences"][0]["preference_key"] == "travel_pace"
    assert signals[0].payload["preferences"][0]["value"] == "轻松"
    assert "Confirmed Travel Preferences" in responses.calls[0]["instructions"]
    assert "旅行节奏: 轻松" in responses.calls[0]["instructions"]


async def test_openai_agent_emits_only_validated_structured_itinerary() -> None:
    responses = FakeResponses(
        [
            FakeResponseStream(itinerary_call_response()),
            FakeResponseStream(SimpleNamespace(id="response-final", output=[]), ["行程已整理"]),
        ]
    )
    agent = LangGraphTravelAgent(
        cast(AsyncOpenAI, SimpleNamespace(responses=responses)),
        await build_router(),
        Skill(name="trip-planner", instructions="test instructions"),
        "gpt-5.6-sol",
        3,
    )
    signals = [signal async for signal in agent.stream("规划杭州一日游", [])]
    itinerary = next(signal for signal in signals if signal.kind == "itinerary")
    assert itinerary.payload["date"] == "2026-11-12"
    assert itinerary.payload["items"][0]["place"] == "西湖"
    assert "submit_itinerary" in responses.calls[0]["tools"][1]["name"]


async def test_legacy_agent_fallback_preserves_the_stream_contract() -> None:
    responses = FakeResponses(
        [FakeResponseStream(SimpleNamespace(id="response-legacy", output=[]), ["兼容输出"])]
    )
    agent = LegacyOpenAITravelAgent(
        cast(AsyncOpenAI, SimpleNamespace(responses=responses)),
        await build_router(),
        Skill(name="trip-planner", instructions="test instructions"),
        "gpt-5.6-sol",
        2,
    )

    signals = [signal async for signal in agent.stream("测试回退", [])]

    assert [signal.kind for signal in signals] == [
        "reasoning_summary",
        "model_start",
        "text_delta",
        "model_result",
    ]
