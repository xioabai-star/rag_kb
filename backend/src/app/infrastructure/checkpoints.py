"""LangGraph SQLite checkpointer 的连接与初始化。"""

from pathlib import Path
import sys
from types import ModuleType

import aiosqlite
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app.infrastructure.database import connect_database
from app.schemas.retrieval import RetrievedChunk


def create_checkpoint_serializer() -> JsonPlusSerializer:
    """恢复持久化检索结果，支持已存会话中的类型路径。"""
    module_name = "app.rag.hybrid_retriever"
    module = ModuleType(module_name)
    module.RetrievedChunk = RetrievedChunk
    sys.modules.setdefault(module_name, module)
    return JsonPlusSerializer(
        allowed_json_modules=[
            ("app", "rag", "hybrid_retriever", "RetrievedChunk"),
            ("app", "schemas", "retrieval", "RetrievedChunk"),
        ],
        allowed_msgpack_modules=[RetrievedChunk, (module_name, "RetrievedChunk")],
    )


async def open_checkpointer(
    db_path: Path,
) -> tuple[aiosqlite.Connection, AsyncSqliteSaver]:
    connection = await connect_database(db_path)
    try:
        checkpointer = AsyncSqliteSaver(
            conn=connection, serde=create_checkpoint_serializer()
        )
        await checkpointer.setup()
    except BaseException:
        await connection.close()
        raise
    return connection, checkpointer
