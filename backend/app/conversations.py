from __future__ import annotations

import asyncio
import json
import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, Protocol
from uuid import uuid4

from app.models import ChatMessage, VerifiedToolResult

type RunStatus = Literal["running", "succeeded", "failed", "cancelled"]


class ConversationNotFoundError(LookupError):
    pass


class ResourceOwnershipError(PermissionError):
    pass


@dataclass
class Conversation:
    conversation_id: str
    profile_id: str
    owner_id: str = "local-demo"
    messages: list[ChatMessage] = field(default_factory=list)
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(frozen=True)
class ConversationSummary:
    conversation_id: str
    profile_id: str
    title: str
    message_count: int
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class AgentRun:
    run_id: str
    conversation_id: str
    owner_id: str
    message_id: str
    model: str
    status: RunStatus
    started_at: datetime
    completed_at: datetime | None
    iterations: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    error_class: str | None


@dataclass(frozen=True)
class ToolCallDiagnostic:
    activity_id: str
    tool_name: str
    status: str
    attempts: int
    duration_ms: int
    error_class: str | None
    completed_at: datetime


class ConversationRepository(Protocol):
    async def initialize(self) -> None: ...

    async def create(
        self, profile_id: str | None = None, owner_id: str = "local-demo"
    ) -> Conversation: ...

    async def get(self, conversation_id: str, owner_id: str | None = None) -> Conversation: ...

    async def list_recent(self, owner_id: str, limit: int = 50) -> list[ConversationSummary]: ...

    async def append(self, conversation_id: str, message: ChatMessage) -> None: ...


class InMemoryConversationRepository:
    def __init__(self, ttl_seconds: int, max_messages: int) -> None:
        self._ttl = timedelta(seconds=ttl_seconds)
        self._max_messages = max_messages
        self._items: dict[str, Conversation] = {}
        self._lock = asyncio.Lock()

    async def initialize(self) -> None:
        return None

    async def create(
        self, profile_id: str | None = None, owner_id: str = "local-demo"
    ) -> Conversation:
        async with self._lock:
            now = datetime.now(UTC)
            conversation = Conversation(
                conversation_id=str(uuid4()),
                profile_id=profile_id or str(uuid4()),
                owner_id=owner_id,
                created_at=now,
                updated_at=now,
                expires_at=now + self._ttl,
            )
            self._items[conversation.conversation_id] = conversation
            return conversation

    async def list_recent(self, owner_id: str, limit: int = 50) -> list[ConversationSummary]:
        async with self._lock:
            self._purge_expired()
            conversations = sorted(
                (item for item in self._items.values() if item.owner_id == owner_id),
                key=lambda item: item.updated_at,
                reverse=True,
            )[:limit]
            return [
                ConversationSummary(
                    conversation_id=item.conversation_id,
                    profile_id=item.profile_id,
                    title=_conversation_title(item.messages),
                    message_count=len(item.messages),
                    created_at=item.created_at,
                    updated_at=item.updated_at,
                )
                for item in conversations
            ]

    async def get(self, conversation_id: str, owner_id: str | None = None) -> Conversation:
        async with self._lock:
            self._purge_expired()
            try:
                conversation = self._items[conversation_id]
            except KeyError as exc:
                raise ConversationNotFoundError(conversation_id) from exc
            if owner_id is not None and conversation.owner_id != owner_id:
                raise ConversationNotFoundError(conversation_id)
            return conversation

    async def append(self, conversation_id: str, message: ChatMessage) -> None:
        async with self._lock:
            self._purge_expired()
            try:
                conversation = self._items[conversation_id]
            except KeyError as exc:
                raise ConversationNotFoundError(conversation_id) from exc
            conversation.messages.append(message)
            conversation.messages[:] = conversation.messages[-self._max_messages :]
            now = datetime.now(UTC)
            conversation.updated_at = now
            conversation.expires_at = now + self._ttl

    def _purge_expired(self) -> None:
        now = datetime.now(UTC)
        expired = [key for key, value in self._items.items() if value.expires_at <= now]
        for key in expired:
            del self._items[key]


class SQLiteConversationRepository:
    def __init__(self, path: Path, ttl_seconds: int, max_messages: int) -> None:
        self._path = path
        self._ttl = timedelta(seconds=ttl_seconds)
        self._max_messages = max_messages
        self._lock = asyncio.Lock()

    async def initialize(self) -> None:
        async with self._lock:
            await asyncio.to_thread(self._initialize_sync)

    async def create(
        self, profile_id: str | None = None, owner_id: str = "local-demo"
    ) -> Conversation:
        async with self._lock:
            return await asyncio.to_thread(self._create_sync, profile_id, owner_id)

    async def get(self, conversation_id: str, owner_id: str | None = None) -> Conversation:
        async with self._lock:
            return await asyncio.to_thread(self._get_sync, conversation_id, owner_id)

    async def list_recent(self, owner_id: str, limit: int = 50) -> list[ConversationSummary]:
        async with self._lock:
            return await asyncio.to_thread(self._list_recent_sync, owner_id, limit)

    async def append(self, conversation_id: str, message: ChatMessage) -> None:
        async with self._lock:
            await asyncio.to_thread(self._append_sync, conversation_id, message)

    async def create_run(
        self, conversation_id: str, owner_id: str, message_id: str, model: str
    ) -> AgentRun:
        async with self._lock:
            return await asyncio.to_thread(
                self._create_run_sync, conversation_id, owner_id, message_id, model
            )

    async def finish_run(
        self,
        run_id: str,
        status: RunStatus,
        *,
        iterations: int = 0,
        input_tokens: int = 0,
        output_tokens: int = 0,
        total_tokens: int = 0,
        error_class: str | None = None,
    ) -> None:
        async with self._lock:
            await asyncio.to_thread(
                self._finish_run_sync,
                run_id,
                status,
                iterations,
                input_tokens,
                output_tokens,
                total_tokens,
                error_class,
            )

    async def complete_run_with_message(
        self,
        run_id: str,
        message: ChatMessage,
        *,
        iterations: int,
        input_tokens: int = 0,
        output_tokens: int = 0,
        total_tokens: int = 0,
    ) -> None:
        async with self._lock:
            await asyncio.to_thread(
                self._complete_run_with_message_sync,
                run_id,
                message,
                iterations,
                input_tokens,
                output_tokens,
                total_tokens,
            )

    async def record_tool_call(
        self,
        run_id: str,
        activity_id: str,
        tool_name: str,
        status: Literal["succeeded", "failed"],
        attempts: int,
        duration_ms: int,
        error_class: str | None,
    ) -> None:
        async with self._lock:
            await asyncio.to_thread(
                self._record_tool_call_sync,
                run_id,
                activity_id,
                tool_name,
                status,
                attempts,
                duration_ms,
                error_class,
            )

    async def remember_tool_result(
        self,
        conversation_id: str,
        run_id: str,
        tool_name: str,
        arguments: dict[str, Any],
        result: dict[str, Any],
    ) -> None:
        async with self._lock:
            await asyncio.to_thread(
                self._remember_tool_result_sync,
                conversation_id,
                run_id,
                tool_name,
                arguments,
                result,
            )

    async def list_recent_tool_results(
        self,
        conversation_id: str,
        owner_id: str,
        *,
        max_age_seconds: int = 1800,
        limit: int = 20,
    ) -> list[VerifiedToolResult]:
        async with self._lock:
            return await asyncio.to_thread(
                self._list_recent_tool_results_sync,
                conversation_id,
                owner_id,
                max_age_seconds,
                limit,
            )

    async def get_run(self, run_id: str, owner_id: str) -> AgentRun:
        async with self._lock:
            return await asyncio.to_thread(self._get_run_sync, run_id, owner_id)

    async def assert_profile_owner(self, profile_id: str, owner_id: str) -> None:
        async with self._lock:
            await asyncio.to_thread(self._assert_profile_owner_sync, profile_id, owner_id)

    async def list_tool_calls(self, run_id: str, owner_id: str) -> list[ToolCallDiagnostic]:
        async with self._lock:
            return await asyncio.to_thread(self._list_tool_calls_sync, run_id, owner_id)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=5000")
        return connection

    def _initialize_sync(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS profiles (
                    profile_id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS conversations (
                    conversation_id TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL,
                    owner_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    FOREIGN KEY (profile_id) REFERENCES profiles(profile_id)
                );
                CREATE INDEX IF NOT EXISTS conversations_expiry_idx ON conversations(expires_at);
                CREATE TABLE IF NOT EXISTS messages (
                    message_id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    sequence INTEGER NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(conversation_id, sequence),
                    FOREIGN KEY (conversation_id) REFERENCES conversations(conversation_id)
                        ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS agent_runs (
                    run_id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    owner_id TEXT NOT NULL,
                    message_id TEXT NOT NULL,
                    model TEXT NOT NULL,
                    status TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    completed_at TEXT,
                    iterations INTEGER NOT NULL DEFAULT 0,
                    input_tokens INTEGER NOT NULL DEFAULT 0,
                    output_tokens INTEGER NOT NULL DEFAULT 0,
                    total_tokens INTEGER NOT NULL DEFAULT 0,
                    error_class TEXT,
                    FOREIGN KEY (conversation_id) REFERENCES conversations(conversation_id)
                        ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS tool_calls (
                    activity_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    attempts INTEGER NOT NULL,
                    duration_ms INTEGER NOT NULL,
                    error_class TEXT,
                    completed_at TEXT NOT NULL,
                    FOREIGN KEY (run_id) REFERENCES agent_runs(run_id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS tool_result_memory (
                    result_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    arguments_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (conversation_id) REFERENCES conversations(conversation_id)
                        ON DELETE CASCADE,
                    FOREIGN KEY (run_id) REFERENCES agent_runs(run_id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS tool_result_memory_lookup_idx
                    ON tool_result_memory(conversation_id, created_at DESC);
                """
            )

    def _create_sync(self, profile_id: str | None, owner_id: str) -> Conversation:
        now = datetime.now(UTC)
        actual_profile_id = profile_id or str(uuid4())
        conversation = Conversation(
            conversation_id=str(uuid4()),
            profile_id=actual_profile_id,
            owner_id=owner_id,
            created_at=now,
            updated_at=now,
            expires_at=now + self._ttl,
        )
        with self._connect() as connection:
            existing = connection.execute(
                "SELECT owner_id FROM profiles WHERE profile_id = ?", (actual_profile_id,)
            ).fetchone()
            if existing is not None and existing["owner_id"] != owner_id:
                raise ResourceOwnershipError("profile belongs to another principal")
            connection.execute(
                "INSERT OR IGNORE INTO profiles(profile_id, owner_id, created_at) VALUES (?, ?, ?)",
                (actual_profile_id, owner_id, now.isoformat()),
            )
            connection.execute(
                """
                INSERT INTO conversations(
                    conversation_id, profile_id, owner_id, created_at, updated_at, expires_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    conversation.conversation_id,
                    conversation.profile_id,
                    owner_id,
                    now.isoformat(),
                    now.isoformat(),
                    conversation.expires_at.isoformat(),
                ),
            )
        return conversation

    def _get_sync(self, conversation_id: str, owner_id: str | None) -> Conversation:
        self._purge_expired_sync()
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT conversation_id, profile_id, owner_id, created_at, updated_at, expires_at
                FROM conversations WHERE conversation_id = ?
                """,
                (conversation_id,),
            ).fetchone()
            if row is None or (owner_id is not None and row["owner_id"] != owner_id):
                raise ConversationNotFoundError(conversation_id)
            message_rows = connection.execute(
                """
                SELECT message_id, role, content, created_at
                FROM messages WHERE conversation_id = ? ORDER BY sequence
                """,
                (conversation_id,),
            ).fetchall()
        return Conversation(
            conversation_id=row["conversation_id"],
            profile_id=row["profile_id"],
            owner_id=row["owner_id"],
            messages=[
                ChatMessage(
                    message_id=item["message_id"],
                    role=item["role"],
                    content=item["content"],
                    created_at=datetime.fromisoformat(item["created_at"]),
                )
                for item in message_rows
            ],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            expires_at=datetime.fromisoformat(row["expires_at"]),
        )

    def _list_recent_sync(self, owner_id: str, limit: int) -> list[ConversationSummary]:
        self._purge_expired_sync()
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    conversation.conversation_id,
                    conversation.profile_id,
                    conversation.created_at,
                    conversation.updated_at,
                    COUNT(message.message_id) AS message_count,
                    (
                        SELECT first_message.content
                        FROM messages AS first_message
                        WHERE first_message.conversation_id = conversation.conversation_id
                            AND first_message.role = 'user'
                        ORDER BY first_message.sequence
                        LIMIT 1
                    ) AS first_user_message
                FROM conversations AS conversation
                LEFT JOIN messages AS message
                    ON message.conversation_id = conversation.conversation_id
                WHERE conversation.owner_id = ?
                GROUP BY conversation.conversation_id
                ORDER BY conversation.updated_at DESC
                LIMIT ?
                """,
                (owner_id, limit),
            ).fetchall()
        return [
            ConversationSummary(
                conversation_id=row["conversation_id"],
                profile_id=row["profile_id"],
                title=_conversation_title_from_text(row["first_user_message"]),
                message_count=int(row["message_count"]),
                created_at=datetime.fromisoformat(row["created_at"]),
                updated_at=datetime.fromisoformat(row["updated_at"]),
            )
            for row in rows
        ]

    def _append_sync(self, conversation_id: str, message: ChatMessage) -> None:
        now = datetime.now(UTC)
        with self._connect() as connection:
            exists = connection.execute(
                "SELECT 1 FROM conversations WHERE conversation_id = ? AND expires_at > ?",
                (conversation_id, now.isoformat()),
            ).fetchone()
            if exists is None:
                raise ConversationNotFoundError(conversation_id)
            row = connection.execute(
                "SELECT COALESCE(MAX(sequence), -1) + 1 AS next_sequence FROM messages "
                "WHERE conversation_id = ?",
                (conversation_id,),
            ).fetchone()
            connection.execute(
                """
                INSERT INTO messages(
                    message_id, conversation_id, sequence, role, content, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    message.message_id,
                    conversation_id,
                    int(row["next_sequence"]),
                    message.role,
                    message.content,
                    message.created_at.isoformat(),
                ),
            )
            self._trim_messages(connection, conversation_id)
            connection.execute(
                "UPDATE conversations SET updated_at = ?, expires_at = ? WHERE conversation_id = ?",
                (now.isoformat(), (now + self._ttl).isoformat(), conversation_id),
            )

    def _create_run_sync(
        self, conversation_id: str, owner_id: str, message_id: str, model: str
    ) -> AgentRun:
        conversation = self._get_sync(conversation_id, owner_id)
        run = AgentRun(
            run_id=str(uuid4()),
            conversation_id=conversation.conversation_id,
            owner_id=owner_id,
            message_id=message_id,
            model=model,
            status="running",
            started_at=datetime.now(UTC),
            completed_at=None,
            iterations=0,
            input_tokens=0,
            output_tokens=0,
            total_tokens=0,
            error_class=None,
        )
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO agent_runs(
                    run_id, conversation_id, owner_id, message_id, model, status, started_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run.run_id,
                    run.conversation_id,
                    run.owner_id,
                    run.message_id,
                    run.model,
                    run.status,
                    run.started_at.isoformat(),
                ),
            )
        return run

    def _finish_run_sync(
        self,
        run_id: str,
        status: RunStatus,
        iterations: int,
        input_tokens: int,
        output_tokens: int,
        total_tokens: int,
        error_class: str | None,
    ) -> None:
        if status == "running":
            raise ValueError("finish status must be terminal")
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE agent_runs SET status = ?, completed_at = ?, iterations = ?,
                    input_tokens = ?, output_tokens = ?, total_tokens = ?, error_class = ?
                WHERE run_id = ? AND status = 'running'
                """,
                (
                    status,
                    datetime.now(UTC).isoformat(),
                    iterations,
                    input_tokens,
                    output_tokens,
                    total_tokens,
                    error_class,
                    run_id,
                ),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("agent run is missing or already terminal")

    def _complete_run_with_message_sync(
        self,
        run_id: str,
        message: ChatMessage,
        iterations: int,
        input_tokens: int,
        output_tokens: int,
        total_tokens: int,
    ) -> None:
        with self._connect() as connection:
            run = connection.execute(
                "SELECT conversation_id FROM agent_runs WHERE run_id = ? AND status = 'running'",
                (run_id,),
            ).fetchone()
            if run is None:
                raise RuntimeError("agent run is missing or already terminal")
            conversation_id = str(run["conversation_id"])
            row = connection.execute(
                "SELECT COALESCE(MAX(sequence), -1) + 1 AS next_sequence FROM messages "
                "WHERE conversation_id = ?",
                (conversation_id,),
            ).fetchone()
            connection.execute(
                """
                INSERT INTO messages(
                    message_id, conversation_id, sequence, role, content, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    message.message_id,
                    conversation_id,
                    int(row["next_sequence"]),
                    message.role,
                    message.content,
                    message.created_at.isoformat(),
                ),
            )
            self._trim_messages(connection, conversation_id)
            now = datetime.now(UTC)
            connection.execute(
                """
                UPDATE agent_runs SET status = 'succeeded', completed_at = ?, iterations = ?,
                    input_tokens = ?, output_tokens = ?, total_tokens = ? WHERE run_id = ?
                """,
                (now.isoformat(), iterations, input_tokens, output_tokens, total_tokens, run_id),
            )
            connection.execute(
                "UPDATE conversations SET updated_at = ?, expires_at = ? WHERE conversation_id = ?",
                (now.isoformat(), (now + self._ttl).isoformat(), conversation_id),
            )

    def _record_tool_call_sync(
        self,
        run_id: str,
        activity_id: str,
        tool_name: str,
        status: str,
        attempts: int,
        duration_ms: int,
        error_class: str | None,
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO tool_calls(
                    activity_id, run_id, tool_name, status, attempts, duration_ms,
                    error_class, completed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(activity_id) DO UPDATE SET
                    status = excluded.status,
                    attempts = excluded.attempts,
                    duration_ms = excluded.duration_ms,
                    error_class = excluded.error_class,
                    completed_at = excluded.completed_at
                """,
                (
                    activity_id,
                    run_id,
                    tool_name,
                    status,
                    attempts,
                    duration_ms,
                    error_class,
                    datetime.now(UTC).isoformat(),
                ),
            )

    def _remember_tool_result_sync(
        self,
        conversation_id: str,
        run_id: str,
        tool_name: str,
        arguments: dict[str, Any],
        result: dict[str, Any],
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO tool_result_memory(
                    conversation_id, run_id, tool_name, arguments_json, result_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    conversation_id,
                    run_id,
                    tool_name,
                    json.dumps(arguments, ensure_ascii=False, sort_keys=True),
                    json.dumps(result, ensure_ascii=False, sort_keys=True),
                    datetime.now(UTC).isoformat(),
                ),
            )

    def _list_recent_tool_results_sync(
        self,
        conversation_id: str,
        owner_id: str,
        max_age_seconds: int,
        limit: int,
    ) -> list[VerifiedToolResult]:
        cutoff = datetime.now(UTC) - timedelta(seconds=max_age_seconds)
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT memory.tool_name, memory.arguments_json, memory.result_json,
                    memory.created_at
                FROM tool_result_memory AS memory
                JOIN conversations AS conversation
                    ON conversation.conversation_id = memory.conversation_id
                WHERE memory.conversation_id = ?
                    AND conversation.owner_id = ?
                    AND memory.created_at >= ?
                ORDER BY memory.created_at DESC
                LIMIT ?
                """,
                (conversation_id, owner_id, cutoff.isoformat(), limit),
            ).fetchall()
        results: list[VerifiedToolResult] = []
        seen: set[tuple[str, str]] = set()
        for row in rows:
            cache_key = (str(row["tool_name"]), str(row["arguments_json"]))
            if cache_key in seen:
                continue
            seen.add(cache_key)
            results.append(
                VerifiedToolResult(
                    tool=row["tool_name"],
                    arguments=json.loads(row["arguments_json"]),
                    result=json.loads(row["result_json"]),
                    created_at=datetime.fromisoformat(row["created_at"]),
                )
            )
        return results

    def _get_run_sync(self, run_id: str, owner_id: str) -> AgentRun:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM agent_runs WHERE run_id = ? AND owner_id = ?",
                (run_id, owner_id),
            ).fetchone()
        if row is None:
            raise ConversationNotFoundError(run_id)
        return AgentRun(
            run_id=row["run_id"],
            conversation_id=row["conversation_id"],
            owner_id=row["owner_id"],
            message_id=row["message_id"],
            model=row["model"],
            status=row["status"],
            started_at=datetime.fromisoformat(row["started_at"]),
            completed_at=(
                datetime.fromisoformat(row["completed_at"]) if row["completed_at"] else None
            ),
            iterations=int(row["iterations"]),
            input_tokens=int(row["input_tokens"]),
            output_tokens=int(row["output_tokens"]),
            total_tokens=int(row["total_tokens"]),
            error_class=row["error_class"],
        )

    def _assert_profile_owner_sync(self, profile_id: str, owner_id: str) -> None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT owner_id FROM profiles WHERE profile_id = ?", (profile_id,)
            ).fetchone()
        if row is None or row["owner_id"] != owner_id:
            raise ConversationNotFoundError(profile_id)

    def _list_tool_calls_sync(self, run_id: str, owner_id: str) -> list[ToolCallDiagnostic]:
        self._get_run_sync(run_id, owner_id)
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT activity_id, tool_name, status, attempts, duration_ms,
                    error_class, completed_at
                FROM tool_calls WHERE run_id = ? ORDER BY completed_at, activity_id
                """,
                (run_id,),
            ).fetchall()
        return [
            ToolCallDiagnostic(
                activity_id=row["activity_id"],
                tool_name=row["tool_name"],
                status=row["status"],
                attempts=int(row["attempts"]),
                duration_ms=int(row["duration_ms"]),
                error_class=row["error_class"],
                completed_at=datetime.fromisoformat(row["completed_at"]),
            )
            for row in rows
        ]

    def _trim_messages(self, connection: sqlite3.Connection, conversation_id: str) -> None:
        connection.execute(
            """
            DELETE FROM messages WHERE conversation_id = ? AND message_id NOT IN (
                SELECT message_id FROM messages WHERE conversation_id = ?
                ORDER BY sequence DESC LIMIT ?
            )
            """,
            (conversation_id, conversation_id, self._max_messages),
        )

    def _purge_expired_sync(self) -> None:
        with self._connect() as connection:
            connection.execute(
                "DELETE FROM conversations WHERE expires_at <= ?",
                (datetime.now(UTC).isoformat(),),
            )


def _conversation_title(messages: list[ChatMessage]) -> str:
    first_user_message = next(
        (message.content for message in messages if message.role == "user"),
        None,
    )
    return _conversation_title_from_text(first_user_message)


def _conversation_title_from_text(content: str | None) -> str:
    if content is None:
        return "新对话"
    normalized = " ".join(content.split())
    return normalized[:80] or "新对话"
