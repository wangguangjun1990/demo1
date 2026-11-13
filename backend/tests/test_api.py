import json
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def parse_events(body: str) -> list[dict[str, Any]]:
    events = []
    for frame in body.strip().split("\n\n"):
        data_lines = [
            line.removeprefix("data: ") for line in frame.splitlines() if line.startswith("data: ")
        ]
        if data_lines:
            events.append(json.loads("\n".join(data_lines)))
    return events


def test_health_and_unknown_conversation(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        demo_mode=True,
        preference_db_path=tmp_path / "preferences.db",
        runtime_db_path=tmp_path / "runtime.db",
    )
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/health/live").json() == {"status": "live"}
        assert client.get("/api/health/ready").status_code == 200
        response = client.post(
            "/api/conversations/missing/messages/stream", json={"content": "hello"}
        )
        assert response.status_code == 404


def test_weather_only_stream_uses_local_tool(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        demo_mode=True,
        preference_db_path=tmp_path / "preferences.db",
        runtime_db_path=tmp_path / "runtime.db",
    )
    with TestClient(create_app(settings)) as client:
        conversation_id = client.post("/api/conversations").json()["conversation_id"]
        response = client.post(
            f"/api/conversations/{conversation_id}/messages/stream",
            json={"content": "杭州明天天气怎么样？"},
        )
        events = parse_events(response.text)
        assert [event["sequence"] for event in events] == list(range(len(events)))
        assert events[0]["event_type"] == "message_start"
        assert events[-1]["event_type"] == "message_end"
        assert any(event["event_type"] == "reasoning_summary" for event in events)
        tools = [
            event["payload"]["tool"] for event in events if event["event_type"] == "tool_start"
        ]
        assert tools == ["query_weather"]
        result = next(event for event in events if event["event_type"] == "tool_result")
        assert result["payload"]["success"] is True
        assert result["payload"]["details"]["condition"] == "多云"


def test_combined_itinerary_stream_uses_weather_and_mcp(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        demo_mode=True,
        preference_db_path=tmp_path / "preferences.db",
        runtime_db_path=tmp_path / "runtime.db",
    )
    with TestClient(create_app(settings)) as client:
        conversation_id = client.post("/api/conversations").json()["conversation_id"]
        response = client.post(
            f"/api/conversations/{conversation_id}/messages/stream",
            json={"content": "根据明天天气规划杭州一日游"},
        )
        events = parse_events(response.text)
        tools = [
            event["payload"]["tool"] for event in events if event["event_type"] == "tool_start"
        ]
        assert tools == ["query_weather", "maps_direction_transit_integrated"]
        mcp_start = next(
            event
            for event in events
            if event["event_type"] == "tool_start" and event["payload"]["source"] == "mcp"
        )
        assert mcp_start["payload"]["tool"] == "maps_direction_transit_integrated"
        assert set(mcp_start["payload"]["arguments"]) == {"origin", "destination", "city"}
        assert any(event["event_type"] == "itinerary" for event in events)
        serialized = response.text.lower()
        assert "api_key" not in serialized
        assert "?key=" not in serialized


def test_profile_api_is_backward_compatible_and_replaces_invalid_ids(
    tmp_path: Path,
) -> None:
    settings = Settings(
        _env_file=None,
        demo_mode=True,
        preference_db_path=tmp_path / "preferences.db",
        runtime_db_path=tmp_path / "runtime.db",
    )
    with TestClient(create_app(settings)) as client:
        legacy = client.post("/api/conversations")
        assert legacy.status_code == 201
        UUID(legacy.json()["profile_id"])

        invalid = client.post("/api/conversations", json={"profile_id": "not-a-uuid"})
        UUID(invalid.json()["profile_id"])
        assert invalid.json()["profile_id"] != "not-a-uuid"

        profile_id = str(uuid4())
        reused = client.post("/api/conversations", json={"profile_id": profile_id})
        assert reused.json()["profile_id"] == profile_id


def test_conversation_history_lists_and_restores_messages(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        demo_mode=True,
        preference_db_path=tmp_path / "preferences.db",
        runtime_db_path=tmp_path / "runtime.db",
    )
    with TestClient(create_app(settings)) as client:
        session = client.post("/api/conversations").json()
        response = client.post(
            f"/api/conversations/{session['conversation_id']}/messages/stream",
            json={"content": "杭州明天天气怎么样？"},
        )
        assert response.status_code == 200

        history = client.get("/api/conversations").json()
        assert history[0]["conversation_id"] == session["conversation_id"]
        assert history[0]["title"] == "杭州明天天气怎么样？"
        assert history[0]["message_count"] == 2

        detail = client.get(f"/api/conversations/{session['conversation_id']}")
        assert detail.status_code == 200
        assert [message["role"] for message in detail.json()["messages"]] == [
            "user",
            "assistant",
        ]


def test_preference_confirmation_persists_and_applies_to_new_conversation(
    tmp_path: Path,
) -> None:
    settings = Settings(
        _env_file=None,
        demo_mode=True,
        preference_db_path=tmp_path / "preferences.db",
        runtime_db_path=tmp_path / "runtime.db",
    )
    with TestClient(create_app(settings)) as client:
        session = client.post("/api/conversations").json()
        profile_id = session["profile_id"]
        first = client.post(
            f"/api/conversations/{session['conversation_id']}/messages/stream",
            json={"content": "我喜欢轻松节奏"},
        )
        first_events = parse_events(first.text)
        suggestion = next(
            event for event in first_events if event["event_type"] == "memory_suggestion"
        )
        assert suggestion["payload"]["preference_key"] == "travel_pace"
        assert suggestion["payload"]["value"] == "轻松"
        assert client.get(f"/api/profiles/{profile_id}/preferences").json() == []

        saved = client.put(
            f"/api/profiles/{profile_id}/preferences/travel_pace",
            json={"value": "轻松"},
        )
        assert saved.status_code == 200
        assert saved.json()["label"] == "旅行节奏"

        next_session = client.post("/api/conversations", json={"profile_id": profile_id}).json()
        second = client.post(
            f"/api/conversations/{next_session['conversation_id']}/messages/stream",
            json={"content": "杭州明天天气怎么样？"},
        )
        second_events = parse_events(second.text)
        memory = next(event for event in second_events if event["event_type"] == "memory_context")
        assert memory["payload"]["preferences"][0]["value"] == "轻松"

        assert client.delete(f"/api/profiles/{profile_id}/preferences/travel_pace").json() == {
            "deleted": True
        }
        client.put(
            f"/api/profiles/{profile_id}/preferences/interests",
            json={"value": ["历史", "美食"]},
        )
        assert client.delete(f"/api/profiles/{profile_id}/preferences").json() == {"cleared": 1}


def test_knowledge_stream_emits_sanitized_citations_before_terminal_event(
    tmp_path: Path,
) -> None:
    settings = Settings(
        _env_file=None,
        demo_mode=True,
        preference_db_path=tmp_path / "preferences.db",
        runtime_db_path=tmp_path / "runtime.db",
    )
    with TestClient(create_app(settings)) as client:
        conversation_id = client.post("/api/conversations").json()["conversation_id"]
        response = client.post(
            f"/api/conversations/{conversation_id}/messages/stream",
            json={"content": "请介绍杭州西湖怎么玩"},
        )
        events = parse_events(response.text)
        event_types = [event["event_type"] for event in events]
        assert "citations" in event_types
        assert event_types.index("citations") < event_types.index("message_end")
        citation = next(event for event in events if event["event_type"] == "citations")["payload"][
            "citations"
        ][0]
        assert citation["citation_id"] == "K1"
        assert citation["source_url"].startswith("https://")
        assert "[K1]" in response.text
        assert str(tmp_path).lower() not in response.text.lower()


def test_demo_profile_and_conversation_access_is_owner_scoped(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        demo_mode=True,
        preference_db_path=tmp_path / "preferences.db",
        runtime_db_path=tmp_path / "runtime.db",
    )
    with TestClient(create_app(settings)) as client:
        first = client.post("/api/conversations").json()
        unknown_profile = str(uuid4())
        assert client.get(f"/api/profiles/{unknown_profile}/preferences").status_code == 404
        assert (
            client.post(
                f"/api/conversations/{first['conversation_id']}/messages/stream",
                json={"content": "你好"},
            ).status_code
            == 200
        )


def test_run_diagnostics_are_owner_scoped_and_content_free(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        demo_mode=True,
        preference_db_path=tmp_path / "preferences.db",
        runtime_db_path=tmp_path / "runtime.db",
    )
    with TestClient(create_app(settings)) as client:
        conversation_id = client.post("/api/conversations").json()["conversation_id"]
        prompt = "杭州明天天气怎么样？"
        response = client.post(
            f"/api/conversations/{conversation_id}/messages/stream",
            json={"content": prompt},
        )
        events = parse_events(response.text)
        run_id = events[0]["payload"]["run_id"]
        diagnostic = client.get(f"/api/runs/{run_id}")
        assert diagnostic.status_code == 200
        payload = diagnostic.json()
        assert payload["status"] == "succeeded"
        assert payload["tool_calls"][0]["tool"] == "query_weather"
        assert payload["tool_calls"][0]["attempts"] == 1
        serialized = diagnostic.text
        assert prompt not in serialized
        assert "arguments" not in serialized
        assert "result" not in serialized
        assert client.get(f"/api/runs/{uuid4()}").status_code == 404
