import asyncio
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.memory import PreferencePayload, PreferenceRepository


async def test_preferences_persist_and_remain_isolated(tmp_path: Path) -> None:
    database = tmp_path / "preferences.db"
    first = PreferenceRepository(database)
    await first.initialize()
    await first.upsert("profile-a", "travel_pace", "轻松")
    await first.upsert("profile-b", "travel_pace", "紧凑")

    reopened = PreferenceRepository(database)
    await reopened.initialize()
    assert [(item.key, item.value) for item in await reopened.list("profile-a")] == [
        ("travel_pace", "轻松")
    ]
    assert [(item.key, item.value) for item in await reopened.list("profile-b")] == [
        ("travel_pace", "紧凑")
    ]


async def test_concurrent_upserts_delete_and_clear(tmp_path: Path) -> None:
    repository = PreferenceRepository(tmp_path / "preferences.db")
    await repository.initialize()
    await asyncio.gather(
        repository.upsert("profile-a", "travel_pace", "轻松"),
        repository.upsert("profile-a", "interests", ["历史", "美食"]),
        repository.upsert("profile-a", "transport_modes", ["公共交通"]),
    )
    assert len(await repository.list("profile-a")) == 3
    assert await repository.delete("profile-a", "travel_pace") is True
    assert await repository.delete("profile-a", "travel_pace") is False
    assert {item.key for item in await repository.list("profile-a")} == {
        "interests",
        "transport_modes",
    }
    assert await repository.clear("profile-a") == 2
    assert await repository.list("profile-a") == []


def test_preference_value_validation() -> None:
    assert PreferencePayload(value=" 轻松 ").value == "轻松"
    assert PreferencePayload(value=["历史", "历史", "美食"]).value == ["历史", "美食"]
    with pytest.raises(ValidationError):
        PreferencePayload(value="")
    with pytest.raises(ValidationError):
        PreferencePayload(value=[])
    with pytest.raises(ValidationError):
        PreferencePayload(value=["x" * 61])
