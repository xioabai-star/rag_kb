"""Agent 工具分发与工具参数提取。"""

from langchain_core.messages import HumanMessage

from app import config
from app.infrastructure.amap_tools import get_amap_tools
from app.infrastructure.llm import llm
from app.schemas.agent import RouteParams
from app.services.reimbursement.service import reimbursement_service


async def tool_node(state: dict) -> dict:
    """工具调度节点（dispatcher）：按 tool_name 分流——报销（默认）/ 出行路线 / 天气。"""
    tool_name = state.get("tool_name")
    user_msg = state["messages"][-1].content

    # ---- 多轮：拼最近对话历史（与 route_intent/rewrite_question 同款；单轮留空 = 原行为不变）----
    history_text = ""
    user_count = sum(1 for m in state["messages"] if isinstance(m, HumanMessage))
    if user_count > 1:
        recent = state["messages"][-config.HISTORY_WINDOW * 2 :]
        history_text = "\n".join(
            f"{'用户' if isinstance(m, HumanMessage) else '助手'}: {m.content}"
            for m in recent
            if m.content
        )

    # ---- route：出行路线（先抽地名参数，再调高德 MCP）----
    if tool_name == "route":
        params = await llm.with_structured_output(RouteParams).ainvoke(
            f"""你是出行参数抽取器。从用户消息中抽取出发地和目的地。
                origin = 出发地，destination = 目的地。例如"从虹桥站到张江怎么走"抽成
                origin="虹桥站"，destination="张江"（只要地名本身，不要"从""到"等修饰词）。
                消息中没有的地名留空，绝不编造。
                只输出抽取结果，不要解释。

                【多轮：地名继承】
                  对话历史：
                  {history_text}
                  用户当前消息可能省略了地名（如"不能坐高铁吗"——是对上一轮路线的追问），
                  此时从对话历史里最近的路线话题继承缺失的 origin/destination；
                  "高铁""公交""打车"等是交通偏好词，不是地名，不要抽入。
                  消息与历史都没有的地名才留空。

            用户消息：{user_msg}
            """
        )
        if not params or not (params.origin and params.destination):
            return {
                "tool_result": "没听清出发地和目的地，请说的更具体些（例如“从虹桥站到张江怎么走”）, 再试一次。"
            }
        return {
            "tool_result": await get_amap_tools().route_plan(
                params.origin, params.destination
            )
        }

    elif tool_name == "weather":
        params = await llm.with_structured_output(RouteParams).ainvoke(
            f"""你是天气参数抽取器，从用户消息中抽取城市名。
            city = 城市名。例如"上海天气"抽成 city="上海"（只要城市名本身，不要"市"等修饰词）。
            出发地 origin 和 目的地 destination 留空不填
            消息中没有的城市名留空，绝不编造。
            只输出抽取结果，不要解释。

            【多轮：城市继承】
              对话历史：
              {history_text}
              用户当前消息可能省略了城市名（如"那明天呢"——接上一轮天气话题），
              此时从对话历史里最近的天气话题继承城市；消息里有城市名就以消息为准。

            用户消息：{user_msg}

        """
        )
        if not params or not params.city:
            return {
                "tool_result": "没听清城市名，请说的更具体些（例如“上海天气”）, 再试一次。"
            }
        return {"tool_result": await get_amap_tools().weather(params.city)}

    # ---- 报销（默认兜底：reimbursement 与 None 都落到这里，老会话零改动兼容）----
    rows = await reimbursement_service.list_recent(state.get("user_id") or "")
    if not rows:
        text = "未查询到该用户的报销单记录。"
    else:
        lines = [
            f"- {row['submitted_at']} {row['expense_type']} ¥{row['amount']:.2f} [{row['status']}]"
            for row in rows
        ]
        text = "该用户的报销单记录（最近的在前）：\n" + "\n".join(lines)
    return {"tool_result": text}
