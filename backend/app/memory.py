from __future__ import annotations

import asyncio
import builtins
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, cast

from pydantic import BaseModel, Field, field_validator

type PreferenceKey = Literal[
    "travel_pace",
    "budget_level",
    "transport_modes",
    "interests",
    "dietary_preferences",
    "accessibility_needs",
]
type PreferenceValue = str | list[str]

PREFERENCE_LABELS: dict[PreferenceKey, str] = {
    "travel_pace": "旅行节奏",
    "budget_level": "预算偏好",
    "transport_modes": "交通偏好",
    "interests": "兴趣偏好",
    "dietary_preferences": "饮食偏好",
    "accessibility_needs": "无障碍需求",
}


class PreferencePayload(BaseModel):
    value: PreferenceValue

    @field_validator("value")
    @classmethod
    def validate_value(cls, value: PreferenceValue) -> PreferenceValue:
        return normalize_preference_value(value)


class TravelPreference(BaseModel):
    profile_id: str
    key: PreferenceKey
    label: str
    value: PreferenceValue
    created_at: datetime
    updated_at: datetime


class MemorySuggestion(BaseModel):
    key: PreferenceKey
    label: str
    value: PreferenceValue
    reason: str = Field(min_length=1, max_length=160)


def normalize_preference_value(value: PreferenceValue) -> PreferenceValue:
    if isinstance(value, str):
        normalized = value.strip()
        if not normalized or len(normalized) > 120:
            raise ValueError("preference value must contain 1 to 120 characters")
        return normalized
    if not 1 <= len(value) <= 8:
        raise ValueError("preference list must contain 1 to 8 items")
    normalized_items = []
    for item in value:
        normalized = item.strip()
        if not normalized or len(normalized) > 60:
            raise ValueError("preference items must contain 1 to 60 characters")
        if normalized not in normalized_items:
            normalized_items.append(normalized)
    return normalized_items


class PreferenceProposalTool:
    name = "propose_travel_preference"
    description = "Propose an explicitly stated travel preference for user confirmation."
    input_schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "key": {"type": "string", "enum": list(PREFERENCE_LABELS)},
            "value": {"type": "string", "minLength": 1, "maxLength": 120},
            "reason": {"type": "string", "minLength": 1, "maxLength": 160},
        },
        "required": ["key", "value", "reason"],
        "additionalProperties": False,
    }

    async def invoke(self, arguments: dict[str, Any]) -> dict[str, Any]:
        key = cast(PreferenceKey, arguments.get("key"))
        if key not in PREFERENCE_LABELS:
            raise ValueError("unknown preference key")
        suggestion = MemorySuggestion(
            key=key,
            label=PREFERENCE_LABELS[key],
            value=arguments.get("value"),
            reason=arguments.get("reason", ""),
        )
        return suggestion.model_dump(mode="json")


class PreferenceRepository:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = asyncio.Lock()

    async def initialize(self) -> None:
        async with self._lock:
            await asyncio.to_thread(self._initialize_sync)

    async def list(self, profile_id: str) -> list[TravelPreference]:
        async with self._lock:
            return await asyncio.to_thread(self._list_sync, profile_id)

    async def upsert(
        self, profile_id: str, key: PreferenceKey, value: PreferenceValue
    ) -> TravelPreference:
        normalized = normalize_preference_value(value)
        async with self._lock:
            return await asyncio.to_thread(self._upsert_sync, profile_id, key, normalized)

    async def delete(self, profile_id: str, key: PreferenceKey) -> bool:
        async with self._lock:
            return await asyncio.to_thread(self._delete_sync, profile_id, key)

    async def clear(self, profile_id: str) -> int:
        async with self._lock:
            return await asyncio.to_thread(self._clear_sync, profile_id)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._path, timeout=5)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize_sync(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS travel_preferences (
                    profile_id TEXT NOT NULL,
                    preference_key TEXT NOT NULL,
                    value_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (profile_id, preference_key)
                )
                """
            )

    def _list_sync(self, profile_id: str) -> builtins.list[TravelPreference]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT profile_id, preference_key, value_json, created_at, updated_at
                FROM travel_preferences
                WHERE profile_id = ?
                ORDER BY preference_key
                """,
                (profile_id,),
            ).fetchall()
        return [self._row_to_preference(row) for row in rows]

    def _upsert_sync(
        self, profile_id: str, key: PreferenceKey, value: PreferenceValue
    ) -> TravelPreference:
        now = datetime.now(UTC).isoformat()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO travel_preferences (
                    profile_id, preference_key, value_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(profile_id, preference_key) DO UPDATE SET
                    value_json = excluded.value_json,
                    updated_at = excluded.updated_at
                """,
                (profile_id, key, json.dumps(value, ensure_ascii=False), now, now),
            )
            row = connection.execute(
                """
                SELECT profile_id, preference_key, value_json, created_at, updated_at
                FROM travel_preferences
                WHERE profile_id = ? AND preference_key = ?
                """,
                (profile_id, key),
            ).fetchone()
        if row is None:
            raise RuntimeError("preference upsert did not return a row")
        return self._row_to_preference(row)

    def _delete_sync(self, profile_id: str, key: PreferenceKey) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM travel_preferences WHERE profile_id = ? AND preference_key = ?",
                (profile_id, key),
            )
        return cursor.rowcount > 0

    def _clear_sync(self, profile_id: str) -> int:
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM travel_preferences WHERE profile_id = ?", (profile_id,)
            )
        return cursor.rowcount

    @staticmethod
    def _row_to_preference(row: sqlite3.Row) -> TravelPreference:
        key = cast(PreferenceKey, row["preference_key"])
        return TravelPreference(
            profile_id=row["profile_id"],
            key=key,
            label=PREFERENCE_LABELS[key],
            value=json.loads(row["value_json"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )
