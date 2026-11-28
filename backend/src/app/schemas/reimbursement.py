"""报销信息的结构化提取结果。"""

from pydantic import BaseModel


class ReimbursementInfoParams(BaseModel):
    """从用户当前消息中提取的报销信息。"""

    city: str | None = None
    nightly_amounts_yuan: list[str] | None = None
    check_in_date: str | None = None
    check_out_date: str | None = None
    reason: str | None = None
