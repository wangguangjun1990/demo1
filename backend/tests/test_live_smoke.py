import os
from datetime import UTC, datetime, timedelta

import pytest
from openai import AsyncOpenAI

from app.amap import AmapMcpClient
from app.config import Settings
from app.weather import OpenMeteoWeatherProvider, WeatherRequest

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_LIVE_SMOKE") != "1", reason="set RUN_LIVE_SMOKE=1 with credentials"
)


async def test_live_model_weather_and_amap_discovery() -> None:
    settings = Settings()
    assert settings.openai_api_key is not None
    assert settings.amap_mcp_url is not None
    client = AsyncOpenAI(
        api_key=settings.openai_api_key.get_secret_value(),
        base_url=settings.openai_base_url,
        timeout=settings.provider_timeout_seconds,
    )
    try:
        model = await client.models.retrieve(settings.openai_model)
        assert model.id == settings.openai_model
    finally:
        await client.close()

    target = datetime.now(UTC).date() + timedelta(days=1)
    forecast = await OpenMeteoWeatherProvider().forecast(
        WeatherRequest(location="杭州", forecast_date=target)
    )
    assert forecast.source == "Open-Meteo"

    amap = AmapMcpClient(url=settings.amap_mcp_url)
    tools = await amap.discover()
    assert tools
    place = await amap.call("maps_text_search", {"keywords": "西湖", "city": "杭州"})
    assert place.get("pois")
    route = await amap.call(
        "maps_direction_walking",
        {"origin": "120.1551,30.2741", "destination": "120.1025,30.2400"},
    )
    assert route.get("source") == "Amap MCP"
