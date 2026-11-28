"""聊天轮次准备与问答事件流。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import TYPE_CHECKING

from app.schemas.chat import ChatTurn
from app.services.errors import InvalidInputError
from app.services.sessions import SessionService

if TYPE_CHECKING:
    from app.services.rag.agent import RAGAgent

TITLE_MAX_LEN = 30


class ChatService:
    def __init__(self, sessions: SessionService, agent: RAGAgent):
        self.sessions = sessions
        self.agent = agent

    async def prepare_turn(
        self, message: str, thread_id: str | None, user_id: str
    ) -> ChatTurn:
        message = message.strip()
        if not message:
            raise InvalidInputError("消息不能为空")
        title = message[:TITLE_MAX_LEN]
        thread_id = await self.sessions.start_turn(user_id, title, thread_id)
        return ChatTurn(thread_id, title, message, user_id)

    async def stream_turn(self, turn: ChatTurn) -> AsyncIterator[dict]:
        yield {
            "event": "session",
            "data": {
                "type": "session",
                "thread_id": turn.thread_id,
                "title": turn.title,
            },
        }
        async for event in self.agent.stream_events(
            turn.thread_id, turn.message, turn.user_id
        ):
            yield event
