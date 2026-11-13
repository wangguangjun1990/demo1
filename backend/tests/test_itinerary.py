from datetime import date

import pytest

from app.models import Itinerary


def test_itinerary_schema_normalizes_date_and_rejects_extra_fields() -> None:
    itinerary = Itinerary.model_validate(
        {
            "title": "杭州一日游",
            "date": "2026-11-12",
            "items": [
                {
                    "time": "09:30",
                    "place": "西湖",
                    "transport_mode": None,
                    "estimated_duration": "2小时",
                    "weather_note": None,
                    "map_url": "https://uri.amap.com/example",
                }
            ],
        }
    )
    assert itinerary.date == date(2026, 11, 12)
    assert itinerary.model_dump(mode="json")["date"] == "2026-11-12"

    with pytest.raises(ValueError):
        Itinerary.model_validate(
            {
                "title": "杭州一日游",
                "date": "2026-11-12",
                "items": [
                    {
                        "time": "9点",
                        "place": "西湖",
                        "transport_mode": None,
                        "estimated_duration": None,
                        "weather_note": None,
                        "map_url": None,
                        "ignored": "not allowed",
                    }
                ],
            }
        )
