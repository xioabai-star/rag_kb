"""FastAPI 入口：HTTP 路由、错误映射、生命周期与静态托管。"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import config
from app.bootstrap import lifespan
from app.infrastructure.logger import RequestTrace, logger
from app.router import api_router
from app.routers.errors import register_error_handlers

app = FastAPI(title="RAG 企业知识库问答系统", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)
register_error_handlers(app)
app.add_middleware(RequestTrace)

app.include_router(api_router, prefix="/api/v1")


if config.STATIC_DIR.exists():
    app.mount(
        "/", StaticFiles(directory=str(config.STATIC_DIR), html=True), name="static"
    )
    logger.info("已挂载前端静态资源: %s", config.STATIC_DIR)
