"""图状态与模型结构化输出。"""

from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel

from app.schemas.retrieval import RetrievedChunk


class RouteIntent(BaseModel):
    """意图分类结果（结构化输出，强制三选一）。"""

    intent: Literal["kb_question", "chitchat", "tool_request", "reimbursement_apply"]
    tool_name: Literal["reimbursement", "route", "weather"] | None = (
        None  # 报销具名：tool_request 三选一；kb/chitchat 不填
    )


class RouteParams(BaseModel):
    """从用户问句里抽取工具所需参数（LLM 即解析器）。"""

    origin: str | None = None  # 起点地名（路线用）
    destination: str | None = None  # 终点地名（路线用）
    city: str | None = None  # 城市名（天气用）


class RAGState(TypedDict):
    """节点间共享的"黑板"：messages 累加，其余字段节点写入即覆盖。"""

    messages: Annotated[
        list[AnyMessage], add_messages
    ]  # 完整对话历史（checkpointer 持久化）
    intent: str  # "kb_question" | "chitchat" | "tool_request"
    tool_name: str | None  # "reimbursement" | "route" | "weather"
    question: str  # 当前轮问题（可能被改写）
    docs: list[RetrievedChunk]  # 混合检索结果
    references: list[dict]  # 引用溯源表 [{index, chunk_id, filename, header, content}]
    answer: str
    status: str  # "ok" | "no_info" | "error"
    user_id: str | None  # 谁在问（API 层注入，工具按人过滤 = 数据隔离）
    tool_result: str | None  # 工具节点的产出（报销记录文本），写给 generate_tool 读
    reimbursement_info: dict  # 已收集的报销申请信息
    reimbursement_missing_fields: list[str]  # 仍需补充的字段
