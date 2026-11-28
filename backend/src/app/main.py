"""FastAPI 入口：HTTP 路由、错误映射、生命周期与静态托管。"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import config
from app.api import auth, chat, documents, sessions
from app.api.errors import register_error_handlers
from app.bootstrap import lifespan
from app.infrastructure.logger import logger

app = FastAPI(title="RAG 企业知识库问答系统", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)
register_error_handlers(app)

for router in (documents.router, chat.router, sessions.router, auth.router):
    app.include_router(router, prefix="/api/v1")


@app.get("/api/v1/health")
async def health() -> dict:
    return {"status": "ok"}


if config.STATIC_DIR.exists():
    app.mount(
        "/", StaticFiles(directory=str(config.STATIC_DIR), html=True), name="static"
    )
    logger.info("已挂载前端静态资源: %s", config.STATIC_DIR)
