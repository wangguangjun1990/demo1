from __future__ import annotations

import asyncio
from dataclasses import dataclass


class ToolApprovalNotFoundError(LookupError):
    pass


@dataclass(frozen=True)
class PendingToolApproval:
    conversation_id: str
    message_id: str
    owner_id: str
    decision: asyncio.Future[bool]


class ToolApprovalManager:
    def __init__(self) -> None:
        self._pending: dict[str, PendingToolApproval] = {}

    def request(
        self,
        activity_id: str,
        *,
        conversation_id: str,
        message_id: str,
        owner_id: str,
    ) -> asyncio.Future[bool]:
        if activity_id in self._pending:
            raise RuntimeError("tool approval already pending")
        decision = asyncio.get_running_loop().create_future()
        self._pending[activity_id] = PendingToolApproval(
            conversation_id=conversation_id,
            message_id=message_id,
            owner_id=owner_id,
            decision=decision,
        )
        decision.add_done_callback(
            lambda completed: self._remove_if_current(activity_id, completed)
        )
        return decision

    def resolve(
        self,
        activity_id: str,
        *,
        conversation_id: str,
        owner_id: str,
        approved: bool,
    ) -> None:
        pending = self._pending.get(activity_id)
        if (
            pending is None
            or pending.conversation_id != conversation_id
            or pending.owner_id != owner_id
            or pending.decision.done()
        ):
            raise ToolApprovalNotFoundError(activity_id)
        pending.decision.set_result(approved)

    def cancel_message(self, message_id: str) -> None:
        for pending in list(self._pending.values()):
            if pending.message_id == message_id and not pending.decision.done():
                pending.decision.cancel()

    def _remove_if_current(
        self, activity_id: str, completed: asyncio.Future[bool]
    ) -> None:
        pending = self._pending.get(activity_id)
        if pending is not None and pending.decision is completed:
            self._pending.pop(activity_id, None)
