"""会话归属、元数据与图状态的协调。"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from app.repositories.session import SessionStore
from app.services.errors import AccessDeniedError, NotFoundError

if TYPE_CHECKING:
    from app.services.rag.agent import RAGAgent


class SessionService:
    def __init__(self, sessions: SessionStore, agent: RAGAgent):
        self.sessions = sessions
        self.agent = agent

    async def _require_owner(
        self, thread_id: str, user_id: str, denied_message: str = "无权访问他人的会话"
    ) -> None:
        owner = await self.sessions.get_owner(thread_id)
        if owner is None:
            raise NotFoundError("会话不存在或已被删除")
        if owner != user_id:
            raise AccessDeniedError(denied_message)

    async def start_turn(
        self, user_id: str, title: str, thread_id: str | None = None
    ) -> str:
        if thread_id is None:
            thread_id = f"thread_{uuid.uuid4().hex[:12]}"
            await self.sessions.create(thread_id, user_id, title)
        else:
            await self._require_owner(thread_id, user_id, "无权限访问他人的会话")
            await self.sessions.touch(thread_id)
        return thread_id

    async def list_sessions(self, user_id: str) -> list[dict]:
        return await self.sessions.list(user_id)

    async def get_messages(self, thread_id: str, user_id: str) -> dict:
        await self._require_owner(thread_id, user_id)
        return await self.agent.get_messages(thread_id)

    async def delete_session(self, thread_id: str, user_id: str) -> None:
        await self._require_owner(thread_id, user_id, "无权删除他人的会话")
        if not await self.sessions.delete(thread_id):
            raise NotFoundError("会话不存在或已被删除")
        await self.agent.clear_messages(thread_id)
