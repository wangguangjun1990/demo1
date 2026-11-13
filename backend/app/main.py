from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from ipaddress import ip_address
from pathlib import Path
from typing import Any, cast
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pythonjsonlogger.json import JsonFormatter

from app.agent import AgentContext, AgentSignal
from app.approvals import ToolApprovalNotFoundError
from app.config import Settings, get_settings
from app.conversations import ConversationNotFoundError, ResourceOwnershipError
from app.memory import PreferenceKey, PreferencePayload, TravelPreference
from app.models import (
    ChatMessage,
    ConversationDetailResponse,
    ConversationSummaryResponse,
    CreateConversationRequest,
    CreateConversationResponse,
    DevelopmentSessionResponse,
    SendMessageRequest,
    StreamEvent,
    ToolApprovalDecisionRequest,
)
from app.security import (
    AuthenticationError,
    Principal,
    PrincipalAuthenticator,
    issue_bearer_token,
    redact,
)
from app.services import AppServices, build_services

logger = logging.getLogger("agent_demo")
handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter("%(asctime)s %(levelname)s %(message)s"))
logger.handlers[:] = [handler]
logger.setLevel(logging.INFO)

DEVELOPMENT_SESSION_SUBJECT = "local-development-user"
DEVELOPMENT_SESSION_TTL = timedelta(hours=8)


async def _with_heartbeats(
    iterator: AsyncIterator[AgentSignal], interval_seconds: float = 10.0
) -> AsyncIterator[AgentSignal | None]:
    async def next_signal() -> AgentSignal:
        return await iterator.__anext__()

    task: asyncio.Task[AgentSignal] | None = None
    try:
        while True:
            if task is None:
                task = asyncio.create_task(next_signal())
            done, _ = await asyncio.wait({task}, timeout=interval_seconds)
            if not done:
                yield None
                continue
            try:
                yield task.result()
            except StopAsyncIteration:
                return
            task = None
    finally:
        if task and not task.done():
            task.cancel()


def create_app(settings: Settings | None = None) -> FastAPI:
    effective_settings = settings or get_settings()
    backend_root = Path(__file__).resolve().parents[1]
    auth_token_secret = (
        effective_settings.auth_token_secret.get_secret_value()
        if effective_settings.auth_token_secret is not None
        else None
    )
    authenticator = PrincipalAuthenticator(
        demo_mode=effective_settings.demo_mode,
        secret=auth_token_secret,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.services = await build_services(effective_settings, backend_root)
        yield

    app = FastAPI(title="Travel Agent Demo", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=effective_settings.allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Request-ID",
            "X-Tool-Approval",
        ],
    )

    @app.middleware("http")
    async def request_guard(request: Request, call_next: Any) -> Any:
        request_id = request.headers.get("X-Request-ID", str(uuid4()))
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > effective_settings.max_request_bytes:
            return JSONResponse(status_code=413, content={"detail": "request too large"})
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "request_complete",
            extra=redact(
                {
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                }
            ),
        )
        return response

    def services(request: Request) -> AppServices:
        return cast(AppServices, request.app.state.services)

    def principal(request: Request) -> Principal:
        try:
            return authenticator.resolve(request.headers.get("Authorization"))
        except AuthenticationError as exc:
            raise HTTPException(
                status_code=401,
                detail="authentication required",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc

    @app.get("/api/health/live")
    async def live() -> dict[str, str]:
        return {"status": "live"}

    @app.get("/api/health/ready")
    async def ready(request: Request) -> JSONResponse:
        readiness = services(request).readiness
        status_code = 200 if readiness.ready else 503
        return JSONResponse(
            status_code=status_code,
            content={
                "status": "ready" if readiness.ready else "not_ready",
                "checks": readiness.checks,
            },
        )

    @app.post(
        "/api/auth/development-session",
        response_model=DevelopmentSessionResponse,
        include_in_schema=(
            effective_settings.app_env == "development" and not effective_settings.demo_mode
        ),
    )
    async def create_development_session(request: Request) -> DevelopmentSessionResponse:
        if (
            effective_settings.app_env != "development"
            or effective_settings.demo_mode
            or auth_token_secret is None
            or not _is_loopback_client(request)
        ):
            raise HTTPException(status_code=404, detail="not found")
        expires_at = datetime.now(UTC) + DEVELOPMENT_SESSION_TTL
        return DevelopmentSessionResponse(
            access_token=issue_bearer_token(
                DEVELOPMENT_SESSION_SUBJECT,
                expires_at,
                auth_token_secret,
            ),
            expires_at=expires_at,
        )

    @app.post(
        "/api/conversations",
        response_model=CreateConversationResponse,
        status_code=status.HTTP_201_CREATED,
    )
    async def create_conversation(
        request: Request, body: CreateConversationRequest | None = None
    ) -> CreateConversationResponse:
        current_principal = principal(request)
        profile_id = _effective_profile_id(body.profile_id if body else None)
        try:
            conversation = await services(request).conversations.create(
                profile_id,
                owner_id=current_principal.subject,
            )
        except ResourceOwnershipError as exc:
            raise HTTPException(status_code=404, detail="profile not found") from exc
        return CreateConversationResponse(
            conversation_id=conversation.conversation_id,
            profile_id=conversation.profile_id,
        )

    @app.get("/api/conversations", response_model=list[ConversationSummaryResponse])
    async def list_conversations(
        request: Request,
        limit: int = Query(default=50, ge=1, le=50),
    ) -> list[ConversationSummaryResponse]:
        current_principal = principal(request)
        conversations = await services(request).conversations.list_recent(
            current_principal.subject,
            limit,
        )
        return [
            ConversationSummaryResponse(
                conversation_id=item.conversation_id,
                profile_id=item.profile_id,
                title=item.title,
                message_count=item.message_count,
                created_at=item.created_at,
                updated_at=item.updated_at,
            )
            for item in conversations
        ]

    @app.get(
        "/api/conversations/{conversation_id}",
        response_model=ConversationDetailResponse,
    )
    async def get_conversation(
        conversation_id: str,
        request: Request,
    ) -> ConversationDetailResponse:
        current_principal = principal(request)
        try:
            conversation = await services(request).conversations.get(
                conversation_id,
                current_principal.subject,
            )
        except ConversationNotFoundError as exc:
            raise HTTPException(status_code=404, detail="conversation not found") from exc
        return ConversationDetailResponse(
            conversation_id=conversation.conversation_id,
            profile_id=conversation.profile_id,
            messages=conversation.messages,
        )

    @app.get(
        "/api/profiles/{profile_id}/preferences",
        response_model=list[TravelPreference],
    )
    async def list_preferences(profile_id: UUID, request: Request) -> list[TravelPreference]:
        current_principal = principal(request)
        try:
            await services(request).conversations.assert_profile_owner(
                str(profile_id), current_principal.subject
            )
        except ConversationNotFoundError as exc:
            raise HTTPException(status_code=404, detail="profile not found") from exc
        return await services(request).preferences.list(str(profile_id))

    @app.put(
        "/api/profiles/{profile_id}/preferences/{key}",
        response_model=TravelPreference,
    )
    async def upsert_preference(
        profile_id: UUID,
        key: PreferenceKey,
        body: PreferencePayload,
        request: Request,
    ) -> TravelPreference:
        current_principal = principal(request)
        try:
            await services(request).conversations.assert_profile_owner(
                str(profile_id), current_principal.subject
            )
        except ConversationNotFoundError as exc:
            raise HTTPException(status_code=404, detail="profile not found") from exc
        return await services(request).preferences.upsert(str(profile_id), key, body.value)

    @app.delete("/api/profiles/{profile_id}/preferences/{key}")
    async def delete_preference(
        profile_id: UUID, key: PreferenceKey, request: Request
    ) -> dict[str, bool]:
        current_principal = principal(request)
        try:
            await services(request).conversations.assert_profile_owner(
                str(profile_id), current_principal.subject
            )
        except ConversationNotFoundError as exc:
            raise HTTPException(status_code=404, detail="profile not found") from exc
        deleted = await services(request).preferences.delete(str(profile_id), key)
        return {"deleted": deleted}

    @app.delete("/api/profiles/{profile_id}/preferences")
    async def clear_preferences(profile_id: UUID, request: Request) -> dict[str, int]:
        current_principal = principal(request)
        try:
            await services(request).conversations.assert_profile_owner(
                str(profile_id), current_principal.subject
            )
        except ConversationNotFoundError as exc:
            raise HTTPException(status_code=404, detail="profile not found") from exc
        cleared = await services(request).preferences.clear(str(profile_id))
        return {"cleared": cleared}

    @app.post("/api/conversations/{conversation_id}/messages/stream")
    async def stream_message(
        conversation_id: str, body: SendMessageRequest, request: Request
    ) -> StreamingResponse:
        service = services(request)
        current_principal = principal(request)
        try:
            conversation = await service.conversations.get(
                conversation_id, owner_id=current_principal.subject
            )
        except ConversationNotFoundError as exc:
            raise HTTPException(status_code=404, detail="conversation not found") from exc

        user_message = ChatMessage(role="user", content=body.content)
        history = list(conversation.messages)
        await service.conversations.append(conversation_id, user_message)
        assistant_message_id = str(uuid4())
        interactive_approval = request.headers.get("X-Tool-Approval") == "required"

        def request_tool_approval(
            activity_id: str,
            _tool: str,
            _source: str,
            _arguments: dict[str, Any],
        ) -> asyncio.Future[bool]:
            return service.tool_approvals.request(
                activity_id,
                conversation_id=conversation_id,
                message_id=assistant_message_id,
                owner_id=current_principal.subject,
            )

        async def generate() -> AsyncIterator[str]:
            sequence = 0
            collected_text = ""
            max_iteration = 0
            input_tokens = 0
            output_tokens = 0
            total_tokens = 0

            def event(event_type: Any, payload: dict[str, Any]) -> str:
                nonlocal sequence
                result = StreamEvent(
                    event_type=event_type,
                    sequence=sequence,
                    conversation_id=conversation_id,
                    message_id=assistant_message_id,
                    payload=redact(payload),
                )
                sequence += 1
                return result.to_sse()

            run = await service.conversations.create_run(
                conversation_id=conversation_id,
                owner_id=conversation.owner_id,
                message_id=assistant_message_id,
                model=(service.settings.openai_model if not service.settings.demo_mode else "demo"),
            )
            logger.info(
                "agent_run_started",
                extra={
                    "run_id": run.run_id,
                    "conversation_id": conversation_id,
                    "model": run.model,
                },
            )
            yield event("message_start", {"status": "started", "run_id": run.run_id})
            try:
                preferences = await service.preferences.list(conversation.profile_id)
                recent_tool_results = await service.conversations.list_recent_tool_results(
                    conversation_id,
                    current_principal.subject,
                )

                async def remember_tool_result(
                    tool_name: str,
                    arguments: dict[str, Any],
                    result: dict[str, Any],
                ) -> None:
                    if tool_name != "query_weather":
                        return
                    await service.conversations.remember_tool_result(
                        conversation_id,
                        run.run_id,
                        tool_name,
                        arguments,
                        result,
                    )

                signals = service.agent.stream(
                    body.content,
                    history,
                    AgentContext(
                        profile_id=conversation.profile_id,
                        preferences=preferences,
                        recent_tool_results=recent_tool_results,
                        request_tool_approval=(
                            request_tool_approval if interactive_approval else None
                        ),
                        remember_tool_result=remember_tool_result,
                    ),
                )
                async for signal in _with_heartbeats(signals):
                    if await request.is_disconnected():
                        raise asyncio.CancelledError
                    if signal is None:
                        yield event("heartbeat", {"status": "active"})
                        continue
                    if signal.kind == "text_delta":
                        collected_text += str(signal.payload.get("content", ""))
                    max_iteration = max(
                        max_iteration,
                        int(signal.payload.get("iteration", 0)),
                    )
                    if signal.kind == "tool_result":
                        success = bool(signal.payload.get("success"))
                        details = signal.payload.get("details", {})
                        error_class = (
                            str(details.get("error"))
                            if isinstance(details, dict) and details.get("error")
                            else None
                        )
                        await service.conversations.record_tool_call(
                            run_id=run.run_id,
                            activity_id=str(signal.payload.get("activity_id", "")),
                            tool_name=str(signal.payload.get("tool", "")),
                            status="succeeded" if success else "failed",
                            attempts=int(signal.payload.get("attempts", 1)),
                            duration_ms=int(signal.payload.get("duration_ms", 0)),
                            error_class=error_class,
                        )
                    if signal.kind == "model_result":
                        usage = signal.payload.get("usage", {})
                        if isinstance(usage, dict):
                            input_tokens += int(usage.get("input_tokens", 0))
                            output_tokens += int(usage.get("output_tokens", 0))
                            total_tokens += int(usage.get("total_tokens", 0))
                    yield event(signal.kind, signal.payload)
                await service.conversations.complete_run_with_message(
                    run.run_id,
                    ChatMessage(
                        message_id=assistant_message_id,
                        role="assistant",
                        content=collected_text,
                    ),
                    iterations=max_iteration,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    total_tokens=total_tokens,
                )
                logger.info(
                    "agent_run_completed",
                    extra={
                        "run_id": run.run_id,
                        "conversation_id": conversation_id,
                        "status": "succeeded",
                        "iterations": max_iteration,
                        "input_tokens": input_tokens,
                        "output_tokens": output_tokens,
                        "total_tokens": total_tokens,
                    },
                )
                yield event(
                    "message_end",
                    {"finish_reason": "stop", "run_id": run.run_id},
                )
            except asyncio.CancelledError:
                await service.conversations.finish_run(
                    run.run_id,
                    "cancelled",
                    iterations=max_iteration,
                    error_class="CancelledError",
                )
                logger.info(
                    "agent_run_completed",
                    extra={
                        "run_id": run.run_id,
                        "conversation_id": conversation_id,
                        "status": "cancelled",
                        "iterations": max_iteration,
                    },
                )
                raise
            except Exception as exc:
                await service.conversations.finish_run(
                    run.run_id,
                    "failed",
                    iterations=max_iteration,
                    error_class=type(exc).__name__,
                )
                logger.exception("turn_failed", extra={"conversation_id": conversation_id})
                yield event(
                    "error",
                    {"code": "turn_failed", "message": "回答生成失败，请稍后重试。"},
                )
            finally:
                service.tool_approvals.cancel_message(assistant_message_id)

        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            },
        )

    @app.post(
        "/api/conversations/{conversation_id}/tool-approvals/{activity_id}"
    )
    async def resolve_tool_approval(
        conversation_id: str,
        activity_id: str,
        body: ToolApprovalDecisionRequest,
        request: Request,
    ) -> dict[str, bool]:
        current_principal = principal(request)
        try:
            services(request).tool_approvals.resolve(
                activity_id,
                conversation_id=conversation_id,
                owner_id=current_principal.subject,
                approved=body.approved,
            )
        except ToolApprovalNotFoundError as exc:
            raise HTTPException(status_code=404, detail="tool approval not found") from exc
        return {"approved": body.approved}

    @app.get("/api/runs/{run_id}")
    async def get_run_diagnostics(run_id: str, request: Request) -> dict[str, Any]:
        current_principal = principal(request)
        try:
            run = await services(request).conversations.get_run(
                run_id, owner_id=current_principal.subject
            )
            tool_calls = await services(request).conversations.list_tool_calls(
                run_id, owner_id=current_principal.subject
            )
        except ConversationNotFoundError as exc:
            raise HTTPException(status_code=404, detail="run not found") from exc
        return {
            "run_id": run.run_id,
            "conversation_id": run.conversation_id,
            "message_id": run.message_id,
            "model": run.model,
            "status": run.status,
            "started_at": run.started_at.isoformat(),
            "completed_at": run.completed_at.isoformat() if run.completed_at else None,
            "iterations": run.iterations,
            "usage": {
                "input_tokens": run.input_tokens,
                "output_tokens": run.output_tokens,
                "total_tokens": run.total_tokens,
            },
            "error_class": run.error_class,
            "tool_calls": [
                {
                    "activity_id": item.activity_id,
                    "tool": item.tool_name,
                    "status": item.status,
                    "attempts": item.attempts,
                    "duration_ms": item.duration_ms,
                    "error_class": item.error_class,
                    "completed_at": item.completed_at.isoformat(),
                }
                for item in tool_calls
            ],
        }

    return app


def _is_loopback_client(request: Request) -> bool:
    if request.client is None:
        return False
    if request.client.host == "testclient":
        return True
    try:
        return ip_address(request.client.host).is_loopback
    except ValueError:
        return False


def _effective_profile_id(value: str | None) -> str:
    if value:
        try:
            return str(UUID(value))
        except ValueError:
            pass
    return str(uuid4())


app = create_app()
