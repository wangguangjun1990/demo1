import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.conversations import (
    ConversationNotFoundError,
    InMemoryConversationRepository,
    SQLiteConversationRepository,
)
from app.models import ChatMessage


async def test_conversations_are_isolated_and_bounded() -> None:
    repository = InMemoryConversationRepository(ttl_seconds=60, max_messages=2)
    first = await repository.create()
    second = await repository.create()

    for content in ("one", "two", "three"):
        await repository.append(first.conversation_id, ChatMessage(role="user", content=content))

    assert [item.content for item in (await repository.get(first.conversation_id)).messages] == [
        "two",
        "three",
    ]
    assert (await repository.get(second.conversation_id)).messages == []


async def test_unknown_conversation_raises() -> None:
    repository = InMemoryConversationRepository(ttl_seconds=60, max_messages=2)
    try:
        await repository.get("missing")
    except ConversationNotFoundError:
        pass
    else:
        raise AssertionError("expected ConversationNotFoundError")


async def test_sqlite_conversation_survives_restart_and_bounds_history(tmp_path: Path) -> None:
    path = tmp_path / "runtime.db"
    repository = SQLiteConversationRepository(path, ttl_seconds=60, max_messages=2)
    await repository.initialize()
    conversation = await repository.create(owner_id="owner-a")
    for content in ("one", "two", "three"):
        await repository.append(
            conversation.conversation_id,
            ChatMessage(role="user", content=content),
        )

    restarted = SQLiteConversationRepository(path, ttl_seconds=60, max_messages=2)
    await restarted.initialize()
    restored = await restarted.get(conversation.conversation_id, owner_id="owner-a")
    assert restored.profile_id == conversation.profile_id
    assert [message.content for message in restored.messages] == ["two", "three"]
    with pytest.raises(ConversationNotFoundError):
        await restarted.get(conversation.conversation_id, owner_id="owner-b")


async def test_recent_conversations_are_titled_ordered_and_owner_scoped(tmp_path: Path) -> None:
    repository = SQLiteConversationRepository(
        tmp_path / "runtime.db", ttl_seconds=60, max_messages=8
    )
    await repository.initialize()
    first = await repository.create(owner_id="owner-a")
    second = await repository.create(owner_id="owner-a")
    await repository.create(owner_id="owner-b")
    await repository.append(
        first.conversation_id,
        ChatMessage(role="user", content="  根据明天天气\n规划杭州一日游  "),
    )
    await repository.append(
        first.conversation_id,
        ChatMessage(role="assistant", content="好的"),
    )

    summaries = await repository.list_recent("owner-a")

    assert [item.conversation_id for item in summaries] == [
        first.conversation_id,
        second.conversation_id,
    ]
    assert summaries[0].title == "根据明天天气 规划杭州一日游"
    assert summaries[0].message_count == 2
    assert summaries[1].title == "新对话"
    assert await repository.list_recent("owner-b") != []
    assert all(
        item.conversation_id != first.conversation_id
        for item in await repository.list_recent("owner-b")
    )


async def test_sqlite_run_and_assistant_message_complete_atomically(tmp_path: Path) -> None:
    repository = SQLiteConversationRepository(
        tmp_path / "runtime.db", ttl_seconds=60, max_messages=4
    )
    await repository.initialize()
    conversation = await repository.create(owner_id="owner-a")
    run = await repository.create_run(
        conversation.conversation_id,
        owner_id="owner-a",
        message_id="assistant-1",
        model="demo",
    )
    await repository.complete_run_with_message(
        run.run_id,
        ChatMessage(message_id="assistant-1", role="assistant", content="done"),
        iterations=2,
    )

    stored_run = await repository.get_run(run.run_id, owner_id="owner-a")
    restored = await repository.get(conversation.conversation_id, owner_id="owner-a")
    assert stored_run.status == "succeeded"
    assert stored_run.iterations == 2
    assert restored.messages[-1].content == "done"


async def test_sqlite_run_records_terminal_failure_and_tool_diagnostics(tmp_path: Path) -> None:
    repository = SQLiteConversationRepository(
        tmp_path / "runtime.db", ttl_seconds=60, max_messages=4
    )
    await repository.initialize()
    conversation = await repository.create(owner_id="owner-a")
    run = await repository.create_run(
        conversation.conversation_id,
        owner_id="owner-a",
        message_id="assistant-1",
        model="gpt-test",
    )
    await repository.record_tool_call(
        run.run_id,
        activity_id="activity-1",
        tool_name="query_weather",
        status="failed",
        attempts=2,
        duration_ms=25,
        error_class="timeout",
    )
    await repository.finish_run(
        run.run_id,
        "failed",
        iterations=1,
        input_tokens=10,
        output_tokens=2,
        total_tokens=12,
        error_class="ToolExecutionError",
    )
    stored = await repository.get_run(run.run_id, owner_id="owner-a")
    tools = await repository.list_tool_calls(run.run_id, owner_id="owner-a")
    assert stored.status == "failed"
    assert stored.total_tokens == 12
    assert tools[0].attempts == 2
    assert tools[0].error_class == "timeout"
    with pytest.raises(ConversationNotFoundError):
        await repository.get_run(run.run_id, owner_id="owner-b")


async def test_sqlite_remembers_recent_tool_results_per_conversation(tmp_path: Path) -> None:
    repository = SQLiteConversationRepository(
        tmp_path / "runtime.db", ttl_seconds=60, max_messages=4
    )
    await repository.initialize()
    conversation = await repository.create(owner_id="owner-a")
    run = await repository.create_run(
        conversation.conversation_id,
        owner_id="owner-a",
        message_id="assistant-1",
        model="gpt-test",
    )
    arguments = {"location": "杭州", "forecast_date": "2026-11-12"}
    result = {"location": "杭州", "temperature_max_c": 18, "source": "test"}

    await repository.remember_tool_result(
        conversation.conversation_id,
        run.run_id,
        "query_weather",
        arguments,
        result,
    )

    remembered = await repository.list_recent_tool_results(
        conversation.conversation_id, "owner-a"
    )
    assert len(remembered) == 1
    assert remembered[0].tool == "query_weather"
    assert remembered[0].arguments == arguments
    assert remembered[0].result == result
    assert await repository.list_recent_tool_results(
        conversation.conversation_id, "owner-b"
    ) == []


async def test_sqlite_expired_conversation_is_purged(tmp_path: Path) -> None:
    path = tmp_path / "runtime.db"
    repository = SQLiteConversationRepository(path, ttl_seconds=60, max_messages=4)
    await repository.initialize()
    conversation = await repository.create()
    expired = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
    with sqlite3.connect(path) as connection:
        connection.execute(
            "UPDATE conversations SET expires_at = ? WHERE conversation_id = ?",
            (expired, conversation.conversation_id),
        )
    with pytest.raises(ConversationNotFoundError):
        await repository.get(conversation.conversation_id)
