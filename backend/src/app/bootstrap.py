"""应用依赖装配与资源生命周期。"""

from contextlib import asynccontextmanager
from functools import lru_cache


@lru_cache
def get_auth_service():
    from app.repositories.user import user_store
    from app.services.auth import AuthService

    return AuthService(user_store)


@lru_cache
def get_rag_agent():
    from app.services.rag.agent import rag_agent

    return rag_agent


@lru_cache
def get_session_service():
    from app.repositories.reimbursement import reimbursement_store
    from app.repositories.session import session_store
    from app.services.sessions import SessionService

    return SessionService(session_store, get_rag_agent(), reimbursement_store)


@lru_cache
def get_chat_service():
    from app.services.chat import ChatService

    return ChatService(get_session_service(), get_rag_agent())


@lru_cache
def get_document_service():
    from app import config
    from app.infrastructure.bm25_index import get_bm25_index
    from app.infrastructure.loader_registry import LoaderRegistry
    from app.infrastructure.vectorstore import get_vectorstore
    from app.services.rag.document_manager import DocumentManager

    return DocumentManager(
        registry=LoaderRegistry(),
        vectorstore=get_vectorstore(),
        bm25=get_bm25_index(),
        docs_db_path=config.DOCS_DB_PATH,
        upload_dir=config.UPLOAD_DIR,
    )


@asynccontextmanager
async def lifespan(app):
    from app.infrastructure.amap_tools import get_amap_tools
    from app.repositories.reimbursement import reimbursement_store
    from app.repositories.session import session_store
    from app.repositories.user import user_store

    resources = [session_store, user_store, reimbursement_store, get_rag_agent()]
    try:
        for resource in resources:
            await resource.init()
        yield
    finally:
        if get_document_service.cache_info().currsize:
            await get_document_service().aclose()
        await get_amap_tools().aclose()
        for resource in reversed(resources):
            await resource.close()
