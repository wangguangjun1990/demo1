from pathlib import Path

import pytest

from app.agent import ToolExecutionError, ToolRouter
from app.amap import AMAP_ALLOWED_TOOLS, AmapMcpError, DemoAmapMcp, McpToolDefinition
from app.knowledge import KnowledgeBase, KnowledgeSearchTool
from app.memory import PreferenceProposalTool
from app.skills import SkillLoader, SkillValidationError
from app.weather import DemoWeatherProvider, WeatherTool


class NoisyAmap(DemoAmapMcp):
    async def discover(self) -> list[McpToolDefinition]:
        tools = await super().discover()
        return [
            *tools,
            McpToolDefinition(name="maps_weather", input_schema={"type": "object"}),
            McpToolDefinition(name="unknown_admin_tool", input_schema={"type": "object"}),
        ]


class IncompleteAmap(DemoAmapMcp):
    async def discover(self) -> list[McpToolDefinition]:
        return [McpToolDefinition(name="maps_geo", input_schema={"type": "object"})]


async def test_router_exposes_only_weather_and_allowlisted_amap_tools() -> None:
    router = ToolRouter(WeatherTool(DemoWeatherProvider()), NoisyAmap())
    await router.initialize()
    assert set(router.inventory()) == {
        "query_weather",
        "submit_itinerary",
        *AMAP_ALLOWED_TOOLS,
    }
    assert "maps_weather" not in router.inventory()


async def test_router_exposes_and_invokes_memory_and_knowledge_tools() -> None:
    knowledge = KnowledgeBase(
        Path(__file__).resolve().parents[1] / "knowledge",
        top_k=3,
        max_document_bytes=65_536,
    )
    knowledge.initialize()
    router = ToolRouter(
        WeatherTool(DemoWeatherProvider()),
        DemoAmapMcp(),
        knowledge=KnowledgeSearchTool(knowledge),
        preference_proposal=PreferenceProposalTool(),
    )
    await router.initialize()
    assert {"search_travel_knowledge", "propose_travel_preference"} <= set(router.inventory())
    search = await router.invoke("search_travel_knowledge", {"query": "杭州西湖步行"})
    assert search["hits"][0]["document_id"] == "hangzhou-west-lake"
    proposal = await router.invoke(
        "propose_travel_preference",
        {"key": "travel_pace", "value": "轻松", "reason": "用户明确说明"},
    )
    assert proposal["label"] == "旅行节奏"


def test_preference_tool_uses_provider_compatible_strict_schema() -> None:
    schema = PreferenceProposalTool.input_schema
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {"key", "value", "reason"}
    assert schema["properties"]["value"]["type"] == "string"
    assert "oneOf" not in str(schema)


async def test_demo_amap_rejects_unapproved_tool() -> None:
    with pytest.raises(AmapMcpError):
        await DemoAmapMcp().call("maps_weather", {})


async def test_router_fails_closed_when_required_mcp_tools_are_missing() -> None:
    router = ToolRouter(WeatherTool(DemoWeatherProvider()), IncompleteAmap())
    with pytest.raises(RuntimeError, match="missing required tools"):
        await router.initialize()


def test_skill_loader_validates_required_sections(tmp_path: Path) -> None:
    invalid = tmp_path / "SKILL.md"
    invalid.write_text("# incomplete", encoding="utf-8")
    with pytest.raises(SkillValidationError):
        SkillLoader(invalid).load()


def test_project_skill_is_valid() -> None:
    path = Path(__file__).resolve().parents[1] / "skills" / "trip-planner" / "SKILL.md"
    skill = SkillLoader(path).load()
    assert skill.name == "trip-planner"
    assert "query_weather" in skill.instructions


async def test_router_rejects_unregistered_invocation() -> None:
    router = ToolRouter(WeatherTool(DemoWeatherProvider()), DemoAmapMcp())
    await router.initialize()
    with pytest.raises(ToolExecutionError, match="tool_not_registered"):
        await router.invoke("unknown", {})


async def test_router_validates_structured_itinerary() -> None:
    router = ToolRouter(WeatherTool(DemoWeatherProvider()), DemoAmapMcp())
    await router.initialize()
    result = await router.invoke(
        "submit_itinerary",
        {
            "title": "杭州一日游",
            "date": "2026-11-12",
            "items": [
                {
                    "time": "09:00",
                    "place": "西湖",
                    "transport_mode": "地铁",
                    "estimated_duration": "30分钟",
                    "weather_note": "多云",
                    "map_url": "https://uri.amap.com/example",
                }
            ],
        },
    )
    assert result["itinerary"]["items"][0]["place"] == "西湖"

    with pytest.raises(ToolExecutionError, match="invalid_arguments"):
        await router.invoke(
            "submit_itinerary",
            {
                "title": "无效行程",
                "date": "2026-11-12",
                "items": [{"time": "tomorrow", "place": "西湖", "unexpected": True}],
            },
        )
