from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx

from app.weather import (
    OpenMeteoWeatherProvider,
    RandomWeatherProvider,
    WeatherFailureCode,
    WeatherRequest,
    WeatherTool,
    WeatherToolError,
)


async def test_random_weather_is_stable_and_labelled_as_simulated() -> None:
    request = WeatherRequest(location="杭州", forecast_date=datetime.now(UTC).date())
    provider = RandomWeatherProvider()

    first = await provider.forecast(request)
    second = await provider.forecast(request)

    assert first.condition == second.condition
    assert first.temperature_min_c == second.temperature_min_c
    assert first.temperature_max_c > first.temperature_min_c
    assert 0 <= first.precipitation_probability_percent <= 100
    assert "模拟天气" in first.source


@respx.mock
async def test_open_meteo_normalizes_forecast() -> None:
    target = datetime.now(UTC).date() + timedelta(days=1)
    respx.get("https://geocoding-api.open-meteo.com/v1/search").mock(
        return_value=httpx.Response(
            200,
            json={
                "results": [
                    {"name": "杭州", "admin1": "浙江", "latitude": 30.2, "longitude": 120.1}
                ]
            },
        )
    )
    respx.get("https://api.open-meteo.com/v1/forecast").mock(
        return_value=httpx.Response(
            200,
            json={
                "daily": {
                    "weather_code": [2],
                    "temperature_2m_max": [24],
                    "temperature_2m_min": [16],
                    "precipitation_probability_max": [20],
                    "wind_speed_10m_max": [12],
                }
            },
        )
    )
    result = await OpenMeteoWeatherProvider().forecast(
        WeatherRequest(location="杭州", forecast_date=target)
    )
    assert result.condition == "局部多云"
    assert result.source == "Open-Meteo"
    assert result.precipitation_probability_percent == 20


async def test_weather_tool_rejects_empty_location() -> None:
    tool = WeatherTool(OpenMeteoWeatherProvider())
    with pytest.raises(WeatherToolError) as error:
        await tool.invoke({"location": " ", "forecast_date": datetime.now(UTC).date().isoformat()})
    assert error.value.code == WeatherFailureCode.VALIDATION


async def test_weather_provider_rejects_unsupported_horizon() -> None:
    target = datetime.now(UTC).date() + timedelta(days=30)
    with pytest.raises(WeatherToolError) as error:
        await OpenMeteoWeatherProvider().forecast(
            WeatherRequest(location="杭州", forecast_date=target)
        )
    assert error.value.code == WeatherFailureCode.VALIDATION


@respx.mock
async def test_weather_provider_handles_rate_limit() -> None:
    target = datetime.now(UTC).date() + timedelta(days=1)
    respx.get("https://geocoding-api.open-meteo.com/v1/search").mock(
        return_value=httpx.Response(429)
    )
    with pytest.raises(WeatherToolError) as error:
        await OpenMeteoWeatherProvider().forecast(
            WeatherRequest(location="杭州", forecast_date=target)
        )
    assert error.value.code == WeatherFailureCode.RATE_LIMIT


@respx.mock
async def test_weather_provider_rejects_malformed_response() -> None:
    target = datetime.now(UTC).date() + timedelta(days=1)
    respx.get("https://geocoding-api.open-meteo.com/v1/search").mock(
        return_value=httpx.Response(200, json={"results": [{"name": "杭州"}]})
    )
    with pytest.raises(WeatherToolError) as error:
        await OpenMeteoWeatherProvider().forecast(
            WeatherRequest(location="杭州", forecast_date=target)
        )
    assert error.value.code == WeatherFailureCode.MALFORMED_RESPONSE
