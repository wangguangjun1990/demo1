from datetime import UTC, date, datetime
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

EventType = Literal[
    "message_start",
    "reasoning_summary",
    "model_start",
    "model_result",
    "tool_approval",
    "tool_reuse",
    "tool_start",
    "tool_result",
    "text_delta",
    "itinerary",
    "memory_context",
    "memory_suggestion",
    "citations",
    "message_end",
    "error",
    "heartbeat",
]


class StreamEvent(BaseModel):
    version: Literal["1"] = "1"
    event_id: str = Field(default_factory=lambda: str(uuid4()))
    event_type: EventType
    sequence: int = Field(ge=0)
    conversation_id: str
    message_id: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    payload: dict[str, Any] = Field(default_factory=dict)

    def to_sse(self) -> str:
        return f"id: {self.event_id}\nevent: {self.event_type}\ndata: {self.model_dump_json()}\n\n"


class CreateConversationRequest(BaseModel):
    profile_id: str | None = None


class CreateConversationResponse(BaseModel):
    conversation_id: str
    profile_id: str


class ConversationSummaryResponse(BaseModel):
    conversation_id: str
    profile_id: str
    title: str
    message_count: int
    created_at: datetime
    updated_at: datetime


class DevelopmentSessionResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime


class SendMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=8000)


class ToolApprovalDecisionRequest(BaseModel):
    approved: bool


class ChatMessage(BaseModel):
    message_id: str = Field(default_factory=lambda: str(uuid4()))
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class VerifiedToolResult(BaseModel):
    tool: str
    arguments: dict[str, Any]
    result: dict[str, Any]
    created_at: datetime


class ConversationDetailResponse(BaseModel):
    conversation_id: str
    profile_id: str
    messages: list[ChatMessage]


class ItineraryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    time: str = Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    place: str = Field(min_length=1, max_length=160)
    transport_mode: str | None = Field(max_length=80)
    estimated_duration: str | None = Field(max_length=80)
    weather_note: str | None = Field(max_length=240)
    map_url: str | None = Field(max_length=2000, pattern=r"^https?://")


class Itinerary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=160)
    date: date | None
    items: list[ItineraryItem] = Field(min_length=1, max_length=24)
