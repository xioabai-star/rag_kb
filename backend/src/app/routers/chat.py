"""流式聊天 HTTP 入口。"""

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.routers.security import get_current_user
from app.routers.sse import event_response
from app.bootstrap import get_chat_service
from app.schemas.chat import ChatRequest
from app.services.chat import ChatService

router = APIRouter(
    prefix="/chat", tags=["chat"], dependencies=[Depends(get_current_user)]
)


@router.post("/stream")
async def chat_stream(
    req: ChatRequest,
    user: dict = Depends(get_current_user),
    service: ChatService = Depends(get_chat_service),
) -> StreamingResponse:
    turn = await service.prepare_turn(req.message, req.thread_id, user["sub"])
    return event_response(service.stream_turn(turn))
