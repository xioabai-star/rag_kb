"""会话归属、元数据与图状态的协调。"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from app.repositories.session import SessionStore
from app.services.errors import AccessDeniedError, NotFoundError

if TYPE_CHECKING:
    from app.repositories.reimbursement import ReimbursementStore
    from app.services.rag.agent import RAGAgent


class SessionService:
    def __init__(self, sessions: SessionStore, agent: RAGAgent, reimbursements: ReimbursementStore | None = None):
        self.sessions = sessions
        self.agent = agent
        self.reimbursements = reimbursements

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
        history = await self.agent.get_messages(thread_id)
        if self.reimbursements is not None:
            messages = history["messages"]
            # 业务库可能已保存草稿，而进程还未来得及保存最后一条聊天消息。
            # 按用户和会话找回缺少的卡片入口，避免刷新后丢失或重复展示。
            linked = {m.get("reimbursement_task_id") for m in messages}
            for task_id in await self.reimbursements.list_thread_tasks(user_id, thread_id):
                if task_id not in linked:
                    messages.append({"role": "assistant", "content": "住宿报销草稿",
                                     "reimbursement_task_id": task_id})
        return history

    async def delete_session(self, thread_id: str, user_id: str) -> None:
        await self._require_owner(thread_id, user_id, "无权删除他人的会话")
        if not await self.sessions.delete(thread_id):
            raise NotFoundError("会话不存在或已被删除")
        await self.agent.clear_messages(thread_id)
