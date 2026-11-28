"""LangGraph 节点装配与条件边。"""

from __future__ import annotations

from typing import TYPE_CHECKING

from langgraph.graph import END, START, StateGraph

from app.schemas.agent import RAGState
from app.tools.dispatcher import tool_node

if TYPE_CHECKING:
    from app.services.rag.hybrid_retriever import HybridRetriever
from app.services.rag.nodes import (
    route_intent,
    chitchat_node,
    rewrite_question,
    retrieve_node,
    route_by_docs,
    generate_node,
    generate_no_info,
    generate_tool,
)


def build_graph(retriever: HybridRetriever, checkpointer=None):
    """构建并编译问答图。checkpointer 传入后即具备多轮会话持久化能力。"""

    async def _retrieve(state: RAGState) -> dict:
        return await retrieve_node(state, retriever)

    builder = StateGraph(RAGState)
    builder.add_node("route_intent", route_intent)
    builder.add_node("chitchat_node", chitchat_node)
    builder.add_node("rewrite_question", rewrite_question)
    builder.add_node("retrieve", _retrieve)
    builder.add_node("generate", generate_node)
    builder.add_node("generate_no_info", generate_no_info)
    builder.add_node("tool_node", tool_node)
    builder.add_node("generate_tool", generate_tool)
    builder.add_edge(START, "route_intent")
    # 意图分流
    builder.add_conditional_edges(
        "route_intent",
        lambda s: s["intent"],
        {
            "kb_question": "rewrite_question",
            "chitchat": "chitchat_node",
            "tool_request": "tool_node",
        },
    )
    # 闲聊问答分支
    builder.add_edge("chitchat_node", END)
    # 知识库问答主线
    builder.add_edge("rewrite_question", "retrieve")
    builder.add_conditional_edges(
        "retrieve",
        route_by_docs,
        {"generate": "generate", "no_info": "generate_no_info"},
    )
    builder.add_edge("generate", END)
    builder.add_edge("generate_no_info", END)

    # 工具调用分支
    builder.add_edge("tool_node", "generate_tool")
    builder.add_edge("generate_tool", END)

    return builder.compile(checkpointer=checkpointer)
