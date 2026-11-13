import pytest

from app.amap import normalize_amap_payload


def test_normalizes_place_candidates_for_clarification() -> None:
    result = normalize_amap_payload(
        "maps_text_search",
        {
            "pois": [
                {
                    "id": "one",
                    "name": "火车站",
                    "city": "杭州",
                    "district": "上城区",
                    "address": "示例路1号",
                    "location": "120.1,30.2",
                    "internal": "not exposed",
                }
            ]
        },
    )
    assert result["pois"][0]["district"] == "上城区"
    assert "internal" not in result["pois"][0]


@pytest.mark.parametrize(
    ("tool", "collection", "expected_mode"),
    [
        ("maps_direction_walking", "paths", "walking"),
        ("maps_direction_driving", "paths", "driving"),
        ("maps_direction_transit_integrated", "transits", "transit_integrated"),
    ],
)
def test_normalizes_route_modes(tool: str, collection: str, expected_mode: str) -> None:
    result = normalize_amap_payload(
        tool,
        {
            "route": {
                "origin": "120.1,30.2",
                "destination": "120.2,30.3",
                collection: [
                    {
                        "distance": "5200",
                        "duration": "1800",
                        "steps": [{"instruction": "向东步行"}],
                    }
                ],
            }
        },
    )
    assert result["mode"] == expected_mode
    assert result["distance_meters"] == "5200"
    assert result["summary"] == ["向东步行"]
