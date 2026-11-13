from __future__ import annotations

import hashlib
import random
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from typing import Any, Protocol

import httpx
from pydantic import BaseModel, Field, ValidationError, field_validator


class WeatherFailureCode(StrEnum):
    VALIDATION = "validation"
    NOT_FOUND = "not_found"
    TIMEOUT = "timeout"
    RATE_LIMIT = "rate_limit"
    UNAVAILABLE = "unavailable"
    MALFORMED_RESPONSE = "malformed_response"


class WeatherToolError(RuntimeError):
    def __init__(self, code: WeatherFailureCode, message: str) -> None:
        super().__init__(message)
        self.code = code


class WeatherRequest(BaseModel):
    location: str = Field(min_length=1, max_length=120)
    forecast_date: date

    @field_validator("location")
    @classmethod
    def strip_location(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("location must not be empty")
        return stripped


class WeatherResult(BaseModel):
    location: str
    forecast_date: date
    condition: str
    temperature_min_c: float
    temperature_max_c: float
    precipitation_probability_percent: int = Field(ge=0, le=100)
    wind_speed_max_kmh: float
    source: str
    retrieved_at: datetime


class WeatherProvider(Protocol):
    async def forecast(self, request: WeatherRequest) -> WeatherResult: ...


WEATHER_CODES = {
    0: "晴",
    1: "大部晴朗",
    2: "局部多云",
    3: "阴",
    45: "雾",
    48: "雾凇",
    51: "小毛毛雨",
    53: "毛毛雨",
    55: "强毛毛雨",
    61: "小雨",
    63: "中雨",
    65: "大雨",
    71: "小雪",
    73: "中雪",
    75: "大雪",
    80: "阵雨",
    81: "中等阵雨",
    82: "强阵雨",
    95: "雷暴",
}


class OpenMeteoWeatherProvider:
    def __init__(self, timeout_seconds: float = 20.0, forecast_days: int = 16) -> None:
        self._timeout = timeout_seconds
        self._forecast_days = forecast_days

    async def forecast(self, request: WeatherRequest) -> WeatherResult:
        today = datetime.now(UTC).date()
        if not today <= request.forecast_date <= today + timedelta(days=self._forecast_days - 1):
            raise WeatherToolError(
                WeatherFailureCode.VALIDATION,
                f"forecast date must be between {today.isoformat()} and "
                f"{(today + timedelta(days=self._forecast_days - 1)).isoformat()}",
            )
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                geo_response = await client.get(
                    "https://geocoding-api.open-meteo.com/v1/search",
                    params={
                        "name": request.location,
                        "count": 1,
                        "language": "zh",
                        "format": "json",
                    },
                )
                self._raise_for_status(geo_response)
                geo = geo_response.json()
                results = geo.get("results") if isinstance(geo, dict) else None
                if not results:
                    raise WeatherToolError(WeatherFailureCode.NOT_FOUND, "location not found")
                place = results[0]
                response = await client.get(
                    "https://api.open-meteo.com/v1/forecast",
                    params={
                        "latitude": place["latitude"],
                        "longitude": place["longitude"],
                        "daily": (
                            "weather_code,temperature_2m_max,temperature_2m_min,"
                            "precipitation_probability_max,wind_speed_10m_max"
                        ),
                        "timezone": "auto",
                        "start_date": request.forecast_date.isoformat(),
                        "end_date": request.forecast_date.isoformat(),
                    },
                )
                self._raise_for_status(response)
                return self._normalize(request, place, response.json())
        except WeatherToolError:
            raise
        except httpx.TimeoutException as exc:
            raise WeatherToolError(
                WeatherFailureCode.TIMEOUT, "weather provider timed out"
            ) from exc
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise WeatherToolError(
                WeatherFailureCode.MALFORMED_RESPONSE,
                "weather provider returned an unusable response",
            ) from exc

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        if response.status_code == 429:
            raise WeatherToolError(WeatherFailureCode.RATE_LIMIT, "weather provider rate limited")
        if response.status_code >= 500:
            raise WeatherToolError(WeatherFailureCode.UNAVAILABLE, "weather provider unavailable")
        response.raise_for_status()

    @staticmethod
    def _normalize(
        request: WeatherRequest, place: dict[str, Any], payload: dict[str, Any]
    ) -> WeatherResult:
        daily = payload["daily"]
        required = (
            "weather_code",
            "temperature_2m_max",
            "temperature_2m_min",
            "precipitation_probability_max",
            "wind_speed_10m_max",
        )
        if any(not isinstance(daily.get(key), list) or not daily[key] for key in required):
            raise WeatherToolError(
                WeatherFailureCode.MALFORMED_RESPONSE, "weather response is missing daily fields"
            )
        code = int(daily["weather_code"][0])
        name_parts = [str(place.get("name", request.location))]
        if admin := place.get("admin1"):
            name_parts.append(str(admin))
        return WeatherResult(
            location=", ".join(dict.fromkeys(name_parts)),
            forecast_date=request.forecast_date,
            condition=WEATHER_CODES.get(code, f"天气代码 {code}"),
            temperature_min_c=float(daily["temperature_2m_min"][0]),
            temperature_max_c=float(daily["temperature_2m_max"][0]),
            precipitation_probability_percent=int(daily["precipitation_probability_max"][0]),
            wind_speed_max_kmh=float(daily["wind_speed_10m_max"][0]),
            source="Open-Meteo",
            retrieved_at=datetime.now(UTC),
        )


class DemoWeatherProvider:
    async def forecast(self, request: WeatherRequest) -> WeatherResult:
        return WeatherResult(
            location=request.location,
            forecast_date=request.forecast_date,
            condition="多云",
            temperature_min_c=16,
            temperature_max_c=24,
            precipitation_probability_percent=20,
            wind_speed_max_kmh=12,
            source="Demo weather data",
            retrieved_at=datetime.now(UTC),
        )


class RandomWeatherProvider:
    """Generate stable simulated weather for a location and date."""

    CONDITIONS = ("晴", "多云", "阴", "小雨", "阵雨", "雾")

    async def forecast(self, request: WeatherRequest) -> WeatherResult:
        seed_material = f"{request.location}|{request.forecast_date.isoformat()}".encode()
        seed = int.from_bytes(hashlib.sha256(seed_material).digest()[:8])
        generator = random.Random(seed)
        minimum = generator.randint(3, 25)
        maximum = minimum + generator.randint(4, 11)
        return WeatherResult(
            location=request.location,
            forecast_date=request.forecast_date,
            condition=generator.choice(self.CONDITIONS),
            temperature_min_c=minimum,
            temperature_max_c=maximum,
            precipitation_probability_percent=generator.randrange(0, 101, 5),
            wind_speed_max_kmh=generator.randint(5, 35),
            source="模拟天气（稳定伪随机）",
            retrieved_at=datetime.now(UTC),
        )


class WeatherTool:
    name = "query_weather"
    description = "查询指定城市或区县在指定日期的天气预报。天气事实只能使用此工具。"
    input_schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "location": {"type": "string", "description": "城市或区县名称"},
            "forecast_date": {"type": "string", "format": "date", "description": "ISO 日期"},
        },
        "required": ["location", "forecast_date"],
        "additionalProperties": False,
    }

    def __init__(self, provider: WeatherProvider) -> None:
        self._provider = provider

    async def invoke(self, arguments: dict[str, Any]) -> dict[str, Any]:
        try:
            request = WeatherRequest.model_validate(arguments)
        except ValidationError as exc:
            raise WeatherToolError(
                WeatherFailureCode.VALIDATION, "invalid weather request"
            ) from exc
        result = await self._provider.forecast(request)
        return result.model_dump(mode="json")
