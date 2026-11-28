"""聊天请求与已准备好的会话轮次。"""

from dataclasses import dataclass

from pydantic import BaseModel


class ChatRequest(BaseModel):
    message: str
    thread_id: str | None = None


@dataclass(frozen=True)
class ChatTurn:
    thread_id: str
    title: str
    message: str
    user_id: str
