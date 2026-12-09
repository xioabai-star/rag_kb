"""汇总业务路由与健康检查。"""

from fastapi import APIRouter

from app.routers import auth, chat, documents, sessions, reimbursement

# 各业务路由声明自己的资源路径，main.py 挂载时统一加上 /api/v1。
api_router = APIRouter()

api_router.include_router(auth.router)
api_router.include_router(chat.router)
api_router.include_router(documents.router)
api_router.include_router(sessions.router)
api_router.include_router(reimbursement.router)

@api_router.get("/health")
async def health() -> dict:
    return {"status": "ok"}
