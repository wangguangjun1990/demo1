from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, Protocol

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import BaseModel, Field

AMAP_ALLOWED_TOOLS = frozenset(
    {
        "maps_geo",
        "maps_text_search",
        "maps_search_detail",
        "maps_distance",
        "maps_direction_walking",
        "maps_direction_driving",
        "maps_direction_transit_integrated",
    }
)


class AmapMcpError(RuntimeError):
    pass


class AmapSchemaMismatchError(AmapMcpError):
    pass


class McpToolDefinition(BaseModel):
    name: str
    description: str = ""
    input_schema: dict[str, Any] = Field(default_factory=dict)


class AmapMcp(Protocol):
    async def discover(self) -> list[McpToolDefinition]: ...
    async def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]: ...


def normalize_amap_payload(name: str, payload: dict[str, Any]) -> dict[str, Any]:
    base: dict[str, Any] = {"source": "Amap MCP", "tool": name}
    if name in {"maps_text_search", "maps_search_detail"}:
        pois = payload.get("pois", [])
        base["pois"] = [
            {
                key: poi.get(key)
                for key in ("id", "name", "address", "city", "district", "location", "type")
                if poi.get(key) is not None
            }
            for poi in pois
            if isinstance(poi, dict)
        ]
        return base
    if name == "maps_geo":
        base["geocodes"] = payload.get("geocodes", [])
        return base
    if name == "maps_distance":
        base["results"] = payload.get("results", payload.get("result", []))
        return base
    if name.startswith("maps_direction_"):
        route = payload.get("route", payload)
        candidates = route.get("paths") or route.get("transits") or []
        first = candidates[0] if candidates and isinstance(candidates[0], dict) else {}
        steps = first.get("steps") or first.get("segments") or []
        base.update(
            {
                "origin": route.get("origin") or payload.get("origin"),
                "destination": route.get("destination") or payload.get("destination"),
                "mode": name.removeprefix("maps_direction_"),
                "distance_meters": first.get("distance") or route.get("distance"),
                "duration_seconds": first.get("duration") or route.get("duration"),
                "summary": [
                    step.get("instruction") or step.get("name")
                    for step in steps
                    if isinstance(step, dict) and (step.get("instruction") or step.get("name"))
                ],
                "map_url": payload.get("map_url") or payload.get("url"),
            }
        )
        return base
    return {**base, "result": payload}


@dataclass
class AmapMcpClient:
    url: str
    timeout_seconds: float = 20.0
    required_tools: frozenset[str] = AMAP_ALLOWED_TOOLS

    @asynccontextmanager
    async def _session(self) -> AsyncIterator[ClientSession]:
        try:
            async with asyncio.timeout(self.timeout_seconds):
                async with streamable_http_client(self.url) as streams:
                    read_stream, write_stream = streams[0], streams[1]
                    async with ClientSession(read_stream, write_stream) as session:
                        await session.initialize()
                        yield session
        except TimeoutError as exc:
            raise AmapMcpError("Amap MCP request timed out") from exc
        except AmapMcpError:
            raise
        except Exception as exc:
            raise AmapMcpError("Amap MCP is unavailable") from exc

    async def discover(self) -> list[McpToolDefinition]:
        async with self._session() as session:
            response = await session.list_tools()
        discovered = [
            McpToolDefinition(
                name=tool.name,
                description=tool.description or "",
                input_schema=tool.input_schema,
            )
            for tool in response.tools
        ]
        names = {tool.name for tool in discovered}
        missing = self.required_tools - names
        if missing:
            raise AmapSchemaMismatchError(
                f"Amap MCP is missing required tools: {', '.join(sorted(missing))}"
            )
        return [tool for tool in discovered if tool.name in self.required_tools]

    async def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name not in self.required_tools or "weather" in name.lower():
            raise AmapMcpError("MCP tool is not allowed")
        async with self._session() as session:
            response = await session.call_tool(name, arguments=arguments)
        if response.is_error:
            raise AmapMcpError("Amap MCP tool returned an error")
        content: list[dict[str, Any]] = []
        structured: dict[str, Any] | None = None
        for item in response.content:
            text = getattr(item, "text", None)
            if isinstance(text, str):
                try:
                    candidate = json.loads(text)
                    if isinstance(candidate, dict):
                        structured = candidate
                except json.JSONDecodeError:
                    pass
            if hasattr(item, "model_dump"):
                content.append(item.model_dump(mode="json"))
            else:
                content.append({"type": "text", "text": str(item)})
        if structured is not None:
            return normalize_amap_payload(name, structured)
        return {"source": "Amap MCP", "tool": name, "content": content}


class DemoAmapMcp:
    async def discover(self) -> list[McpToolDefinition]:
        return [
            McpToolDefinition(
                name=name,
                description=f"Demo definition for {name}",
                input_schema={"type": "object", "additionalProperties": True},
            )
            for name in sorted(AMAP_ALLOWED_TOOLS)
        ]

    async def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name not in AMAP_ALLOWED_TOOLS or "weather" in name.lower():
            raise AmapMcpError("MCP tool is not allowed")
        if name == "maps_text_search":
            keyword = str(arguments.get("keywords", "目的地"))
            return {
                "source": "Amap MCP demo data",
                "tool": name,
                "pois": [
                    {
                        "id": "demo-poi-1",
                        "name": keyword,
                        "address": "示例地址",
                        "city": str(arguments.get("city", "杭州")),
                        "location": "120.1551,30.2741",
                    }
                ],
            }
        return {
            "source": "Amap MCP demo data",
            "tool": name,
            "origin": arguments.get("origin", "出发地"),
            "destination": arguments.get("destination", "目的地"),
            "mode": name.removeprefix("maps_direction_"),
            "distance_meters": 5200,
            "duration_seconds": 1800,
            "summary": "示例路线，仅用于本地界面演示",
            "map_url": "https://uri.amap.com/navigation",
        }
