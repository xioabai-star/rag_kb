"""报销信息的结构化提取结果。"""

from datetime import date
from typing import Annotated
from uuid import UUID
from pydantic import BaseModel, Field, StringConstraints

class ReimbursementInfoParams(BaseModel):
    """从用户当前消息中提取的报销信息。"""

    city: str | None = None
    nightly_amounts_yuan: list[str] | None = None
    check_in_date: str | None = None
    check_out_date: str | None = None
    reason: str | None = None

class DraftVersion(BaseModel):
    """客户端上次读取的草稿版本，用于检查用户操作的是否仍是同一版。"""
    expected_revision: int = Field(ge=1, le=9223372036854775807)


class ConfirmReimbursementRequest(DraftVersion):
    """一次确认生成一个 UUID；客户端重发同一次请求时沿用该值。"""
    idempotency_key: UUID


class ReviseReimbursementRequest(DraftVersion):
    city: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    check_in_date: date
    check_out_date: date
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    nightly_amount_fen: list[Annotated[int, Field(strict=True, ge=0)]] = Field(min_length=1)
