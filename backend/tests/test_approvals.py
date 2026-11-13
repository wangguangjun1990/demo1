import asyncio

import pytest

from app.approvals import ToolApprovalManager, ToolApprovalNotFoundError


async def test_tool_approval_is_scoped_to_owner_and_conversation() -> None:
    manager = ToolApprovalManager()
    decision = manager.request(
        "activity-1",
        conversation_id="conversation-1",
        message_id="message-1",
        owner_id="owner-1",
    )

    with pytest.raises(ToolApprovalNotFoundError):
        manager.resolve(
            "activity-1",
            conversation_id="conversation-1",
            owner_id="owner-2",
            approved=True,
        )

    manager.resolve(
        "activity-1",
        conversation_id="conversation-1",
        owner_id="owner-1",
        approved=True,
    )
    assert await decision is True


async def test_cancelling_message_cancels_pending_approval() -> None:
    manager = ToolApprovalManager()
    decision = manager.request(
        "activity-1",
        conversation_id="conversation-1",
        message_id="message-1",
        owner_id="owner-1",
    )

    manager.cancel_message("message-1")

    with pytest.raises(asyncio.CancelledError):
        await decision
