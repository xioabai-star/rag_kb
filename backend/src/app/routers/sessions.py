"""会话列表、历史读取与删除的 HTTP 入口。"""

from fastapi import APIRouter, Depends

from app.routers.security import get_current_user
from app.bootstrap import get_session_service
from app.services.sessions import SessionService

router = APIRouter(
    prefix="/sessions", tags=["sessions"], dependencies=[Depends(get_current_user)]
)


@router.get("")
async def list_sessions(
    user: dict = Depends(get_current_user),
    service: SessionService = Depends(get_session_service),
) -> dict:
    return {"sessions": await service.list_sessions(user["sub"])}


@router.get("/{thread_id}/messages")
async def get_messages(
    thread_id: str,
    user: dict = Depends(get_current_user),
    service: SessionService = Depends(get_session_service),
) -> dict:
    return await service.get_messages(thread_id, user["sub"])


@router.delete("/{thread_id}")
async def delete_session(
    thread_id: str,
    user: dict = Depends(get_current_user),
    service: SessionService = Depends(get_session_service),
) -> dict:
    await service.delete_session(thread_id, user["sub"])
    return {"ok": True}
