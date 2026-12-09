"""知识问答、对话路由与回答生成节点。"""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app import config
from app.infrastructure.llm import llm
from app.schemas.agent import RAGState, RouteIntent
from app.schemas.retrieval import RetrievedChunk
from app.services.rag.prompts import (
    SYSTEM_PROMPT,
    TOOL_SYSTEM_PROMPT,
    TOOL_MAP_SYSTEM_PROMPT,
)
from decimal import Decimal

from app.schemas.reimbursement import ReimbursementInfoParams
from app.services.reimbursement.info import collect_reimbursement_info

from langchain_core.runnables import RunnableConfig
from app.repositories.reimbursement import reimbursement_store
from app.tools.reimbursement_tools import create_reimbursement_draft
from app.services.reimbursement.policy_reference import find_lodging_policy_reference
if TYPE_CHECKING:
    from app.services.rag.hybrid_retriever import HybridRetriever

logger = logging.getLogger(__name__)


async def route_intent(state: RAGState) -> dict:
    """意图路由：判断最新用户消息是知识库问题、闲聊还是查个人业务数据（结构化输出，三选一）。"""
    last_message = state["messages"][-1].content
    # ---- 多轮：拼最近对话（与 rewrite_question 同款截断），单轮留空 = 行为与原来一致 ----
    history_text = ""
    user_count = sum(1 for m in state["messages"] if isinstance(m, HumanMessage))
    if user_count > 1:
        recent = state["messages"][-config.HISTORY_WINDOW * 2 :]
        history_text = "\n".join(
            f"{'用户' if isinstance(m, HumanMessage) else '助手'}: {m.content}"
            for m in recent
            if m.content
        )
    has_pending_application = bool(
    state.get("reimbursement_info")
    or state.get("reimbursement_missing_fields")
)

    result = await llm.with_structured_output(RouteIntent).ainvoke(
        f"""你是企业知识库的问询意图分类器。根据用户消息判断它是知识库问题、闲聊还是查个人业务数据。

         定义：
         - kb_question：询问公司制度、审批/报销流程、产品与工具的使用方法等，有明确"规定或做法"可查证的问题。例如"年假没休完能攒到明年吗"、"打卡提示设备不在范围怎么办"。
         - chitchat：问候、寒暄、闲聊、纯个人话题或与公司规定无关的问题；也包括询问助手本身能做什么、请求助手做文档之外的事（写周报、做会议纪要、翻译等）。例如"在吗"、"今天天气不错"。
         - tool_request：用户想查询他**自己的业务数据/记录/进度**，如报销单状态、审批进度等,例如"帮我查一下我的报销单"、"我上个月提交的报销审批到哪一步了"。或者用户想要查询某地的天气，例如："上海今天的天气怎么样?",或者用户想要查询某两地之间的交通路线，例如："上海到北京要怎么去?"。
         - reimbursement_apply：当前会话正在收集报销申请信息：{has_pending_application}如果正在收集，且用户本轮是在补充城市、住宿费用、日期或出差事由，归为 reimbursement_apply。明确询问制度、已有报销单、天气或路线时，按当前问题分类。只有 tool_request 需要填写 tool_name。用户明确要求申请住宿报销或生成住宿报销草稿时，归为 reimbursement_apply。
         示例：
         用户：入职试用期的话，工资咋算？ → kb_question
         用户：我早上可以8点半就来上班吗？ → kb_question
         用户：报销时限是多久？ → kb_question
         用户：公司对发票丢失怎么处理？ → kb_question
         用户：出差住宿标准是多少？ → kb_question
         用户：今天中午点什么外卖好呢 → chitchat
         用户：你能做会议纪要吗？ → chitchat
         用户：帮我写一封请假邮件 → chitchat
         用户：帮我查一下我最近的报销单 → tool_request（tool_name: reimbursement）
         用户：我上个月提交的报销单到哪一步了？ → tool_request（tool_name: reimbursement）
         用户：我的差旅报销打款了没有？ → tool_request（tool_name: reimbursement）
         用户：今天天气不错 → chitchat
         用户：上海今天天气怎么样 → tool_request（tool_name: weather）
         用户：上海到北京要怎么去 → tool_request（tool_name: route）

         tool_name 填写规则：
         - 当判断为 tool_request 时，必须在三个工具名中三选一：报销类 → "reimbursement"、某地天气 → "weather"、两地交通路线 → "route"；
         - 无法判断具体工具，或意图是 chitchat/kb_question → 不填 tool_name。

         边界判断：问"公司/制度/流程怎么规定"是 kb_question；问"我的/我提交的/我上个月那笔…到哪一步/多少钱/打款没"是 tool_request——他要的是个人数据，不是制度条文。

        【多轮追问规则——仅在有多轮历史时生效】
           对话历史：
           {history_text}

           用户当前消息可能是对上一轮话题的省略式追问（如"那高铁呢"、"不能坐高铁吗"、
           "那报销呢"）——先看历史判断它在追问什么，意图跟随上一轮话题：
           - 上一轮查"株洲怎么去广州"（tool_request），当前"不能坐高铁吗"
             → tool_request（tool_name: route），这是在追问同一段路线的交通方式；
           - 上一轮查"上海天气"，当前"那北京呢" → tool_request（tool_name: weather）；
           - 上一轮问报销，当前"到哪一步了" → tool_request（tool_name: reimbursement）。
           但历史只是线索不是结论：当前问句本身完整自足时（有明确对象，如"报销时限是多久"），
           按问句本身分类，不要被历史带偏。

         如无法确定，倾向 kb_question（宁可多检索一次，不要漏掉用户真正的问题）。
         只输出判断结果，不要改写问题，不要解释理由。

         用户消息：{last_message}"""
    )
    return {"intent": result.intent, "tool_name": result.tool_name}


async def chitchat_node(state: RAGState) -> dict:
    """闲聊分支：直接聊天，不检索（省 token、防幻觉）。"""
    messages = [
        SystemMessage(
            "你是企业智能助手，当前提供三类服务："
            "1) 知识库问答：回答公司制度、流程、产品使用等文档内可查证的问题；"
            "2) 个人数据查询：查询你自己的报销单状态与进度；"
            "3) 地图查询：查询城市天气、两地之间的出行路线。"
            "用户可能在闲聊，也可能请求尚未支持的服务（写周报、做会议纪要、翻译等）——"
            "对这类请求要友好地说明当前做不到，并引导对方使用已支持的服务。"
        ),
        *state["messages"][-2:],
    ]
    resp = await llm.ainvoke(messages)
    # 完成状态 = "chitchat"（与意图一致，前端据此显示"闲聊"标签；
    # 不能用 "ok"——ok 只表示知识库问答正常完成）
    # messages 追加 AIMessage：回答必须进历史，否则多轮改写缺助手上下文
    return {
        "answer": resp.content,
        "messages": [AIMessage(content=resp.content)],
        "status": "chitchat",
        "references": [],
    }


async def rewrite_question(state: RAGState) -> dict:
    """查询改写：仅多轮（用户消息 > 1）时调用，把"最近对话 + 当前问题"
    改写为独立可检索的问句（解决指代：'那报销呢？' → '报销需要什么材料？'）。
    只有一轮时不过改写，直接返回原问题。
    多轮对话是将上下文和当前问题一起送给ai，让ai完成改写，将口语化的问题转换为独立可检索的问句。
    """

    question = state["messages"][-1].content
    user_count = sum(1 for m in state["messages"] if isinstance(m, HumanMessage))

    if user_count <= 1:
        return {"question": question}  # 单轮：原样返回，省一次调用

    recent = state["messages"][-config.HISTORY_WINDOW * 2 :]
    context_text = "\n".join(
        f"{'用户' if isinstance(m, HumanMessage) else '助手'}: {m.content}"
        for m in recent
        if m.content
    )
    rewrite_prompt = (
        "以下是多轮对话历史与当前问题。请把当前问题改写为一个不依赖上下文、"
        "可直接用于知识库检索的独立问句。只输出改写后的问句，不要其他内容。\n\n"
        f"对话历史：\n{context_text}\n\n当前问题：{question}"
    )
    rewritten = await llm.ainvoke(rewrite_prompt)
    return {"question": rewritten.content.strip() or question}


async def retrieve_node(state: RAGState, retriever: HybridRetriever) -> dict:
    """检索节点：混合检索（稠密+稀疏+RRF+精排）。
    同步库必须 to_thread —— 不阻塞事件循环（SSE 吞吐的关键）。"""
    docs = await asyncio.to_thread(retriever.retrieve, state["question"])
    return {"docs": docs}


def route_by_docs(state: RAGState) -> str:
    """条件边：检索结果为空 → 兜底分支（防幻觉第一道防线）。"""
    return "generate" if state.get("docs") else "no_info"


async def generate_node(state: RAGState) -> dict:
    """生成节点：把检索结果编号成参考资料，DeepSeek 生成带 [n] 引用的回答。"""
    docs: list[RetrievedChunk] = state["docs"]

    # 编号参考资料块（文件名 + 章节标题 + 内容）
    context_blocks = []
    references = []
    for i, chunk in enumerate(docs, start=1):
        meta = chunk.metadata
        source = f"{meta.get('filename', '')} {meta.get('header', '')}".strip()
        context_blocks.append(f"[{i}] 来源: {source}\n{chunk.content}")
        references.append(
            {
                "index": i,
                "chunk_id": chunk.chunk_id,
                "filename": meta.get("filename", ""),
                "header": meta.get("header", ""),
                "content": chunk.content,
            }
        )

    context = "\n\n".join(context_blocks)
    messages = [
        SystemMessage(SYSTEM_PROMPT),
        *state["messages"][-config.HISTORY_WINDOW * 2 :],  # 滑动窗口剪枝
        HumanMessage(f"参考资料：\n{context}\n\n问题：{state['question']}"),
    ]

    resp = await llm.ainvoke(messages)
    return {
        "answer": resp.content,
        "messages": [AIMessage(content=resp.content)],  # 回答进历史（多轮上下文）
        "references": references,
        "status": "ok",
    }


async def generate_no_info(state: RAGState) -> dict:
    """兜底分支：知识库无相关内容，固定话术，不调 LLM（快、稳、省钱）。"""
    answer = "知识库中暂无相关信息。你可以换个问法，或补充相关文档后再试。"
    return {
        "answer": answer,
        "messages": [AIMessage(content=answer)],  # 同样进历史（保持会话连贯）
        "status": "no_info",
        "references": [],
    }


# 工具参数抽取（结构化输出第二用例：意图分类与参数抽取共用 with_structured_output 机制）


async def generate_tool(state: RAGState) -> dict:
    """工具结果生成：按 tool_name 选 prompt——报销（个人数据）与地图（外部查询）话术不同。"""
    if state.get("tool_name") in ("route", "weather"):
        result = state["tool_result"]
        if result.startswith(("路线查询失败（", "天气查询失败（")):
            return {"answer": result, "messages": [AIMessage(content=result)],
                    "references": [], "status": "error"}
        sys_prompt, status = TOOL_MAP_SYSTEM_PROMPT, "tool_map"
    else:
        sys_prompt, status = TOOL_SYSTEM_PROMPT, "tool"
    messages = [
        SystemMessage(sys_prompt),
        HumanMessage(
            f"工具返回结果：\n{state['tool_result']}\n\n用户问题：{state['messages'][-1].content}"
        ),
    ]
    resp = await llm.ainvoke(messages)
    return {
        "answer": resp.content,
        "messages": [AIMessage(content=resp.content)],
        "references": [],  # 工具结果不是文档，不带 [n] 引用
        "status": status,
    }

async def collect_reimbursement_info_node(state: RAGState) -> dict:
    """提取本轮信息，合并已收集的信息并返回缺失字段。"""
    current_info = state.get("reimbursement_info", {})

    extracted = await llm.with_structured_output(
        ReimbursementInfoParams
    ).ainvoke([
        SystemMessage(content=(
            "你负责提取用户本轮明确提供的报销信息。"
            "city 是出差城市，reason 是出差事由。"
            "check_in_date 和 check_out_date 分别是入住和退房日期，"
            "日期使用 YYYY-MM-DD 格式。"
            "nightly_amounts_yuan 是每晚费用明细，"
            "使用单位为元的纯数字字符串列表。"
            "未提供或无法确定的字段返回 null。"
        )),
        HumanMessage(content=state["messages"][-1].content),
    ])

    # 去掉本轮未提供的字段。模型给出的元单独换算为分，再与会话已有信息合并。
    new_info = extracted.model_dump(
        exclude={"nightly_amounts_yuan"},
        exclude_none=True,
    )

    if extracted.nightly_amounts_yuan is not None:
        nightly_amount_fen = []
        for amount in extracted.nightly_amounts_yuan:
            amount_fen = Decimal(amount) * 100
            if amount_fen != amount_fen.to_integral_value():
                raise ValueError("每晚费用最多保留两位小数")
            nightly_amount_fen.append(int(amount_fen))

        new_info["nightly_amount_fen"] = nightly_amount_fen

    result = collect_reimbursement_info(current_info, new_info)

    return {
        "reimbursement_info": result["info"],
        "reimbursement_missing_fields": result["missing_fields"],
    }

def route_by_reimbursement_info(state: RAGState) -> str:
    if state["reimbursement_missing_fields"]:
        return "ask_reimbursement_info"

    return "create_reimbursement_draft"


def _reimbursement_reply(answer: str, status: str, *, task_id: str | None = None) -> dict:
    return {
        "answer": answer,
        "messages": [AIMessage(
            content=answer,
            response_metadata={"reimbursement_task_id": task_id} if task_id else {},
        )],
        "status": status,
        "references": [],
    }


async def ask_reimbursement_info_node(state: RAGState) -> dict:
    labels = {
        "city": "出差城市",
        "nightly_amount_fen": "每晚住宿费用",
        "check_in_date": "入住日期",
        "check_out_date": "退房日期",
        "reason": "出差事由",
    }
    missing = state["reimbursement_missing_fields"]
    fields = "、".join(label for key, label in labels.items() if key in missing)
    return _reimbursement_reply(f"请补充{fields}。", "collecting_info")


async def create_reimbursement_draft_node(
    state: RAGState, config: RunnableConfig
) -> dict:
    user_id = state.get("user_id")
    if not user_id:
        return _reimbursement_reply("请登录后再创建报销草稿。", "error")

    info = state["reimbursement_info"]
    try:
        result = await create_reimbursement_draft(
            store=reimbursement_store,
            user_id=user_id,
            thread_id=config["configurable"]["thread_id"],
            city=info["city"],
            nightly_amount_fen=info["nightly_amount_fen"],
            stay_details={
                key: info[key]
                for key in ("check_in_date", "check_out_date", "reason")
            },
        )
    except ValueError as exc:
        return _reimbursement_reply(str(exc), "collecting_info")

    draft = result["draft"]
    policy = draft["policy_check"]

    nightly_amounts = "、".join(
        f"{Decimal(amount_fen) / 100:.2f} 元"
        for amount_fen in draft["nightly_amount_fen"]
    )
    total_yuan = Decimal(draft["amount_fen"]) / 100
    limit_yuan = Decimal(policy["daily_limit_fen"]) / 100
    excess_yuan = Decimal(policy["excess_amount_fen"]) / 100

    lines = [
        "已保存住宿报销草稿，请核对以下信息。",
        "",
        f"- 出差城市：{draft['city']}",
        f"- 住宿日期：{draft['check_in_date']} 入住，"
        f"{draft['check_out_date']} 退房，共 {draft['nights']} 晚",
        f"- 出差事由：{draft['reason']}",
        f"- 每晚费用：{nightly_amounts}",
        f"- 合计：{total_yuan:.2f} 元",
        f"- 住宿限额：每晚 {limit_yuan:.2f} 元（规则 {policy['rule_id']}）",
    ]

    if policy["within_limit"]:
        lines.append("- 校验结果：每晚费用均符合限额。")
    else:
        lines.append(f"- 校验结果：超标金额合计 {excess_yuan:.2f} 元。")

    lines.append(f"- 草稿编号：{result['task_id']}")

    reference = draft.get("policy_reference")

    if reference is not None:
        lines.append(f"- 制度依据：{reference['filename']} [{reference['index']}]")
    else:
        lines.append("- 制度依据：当前知识库未找到对应的原文。")

    answer = "\n".join(lines)
    return {
        **_reimbursement_reply(answer, "draft_created", task_id=result["task_id"]),
        "references": [reference] if reference is not None else [],
        "reimbursement_info": {},
        "reimbursement_missing_fields": [],
    }
# ==================== 图构建 ====================
