from decimal import Decimal

from app.infrastructure.vectorstore import get_vectorstore


def find_lodging_policy_reference(
    rule_id: str, daily_limit_fen: int
) -> dict | None:
    """从已入库的差旅制度中查找同时匹配费用项目和限额的原文片段。"""
    if rule_id != "CW-2024-003":
        return None

    limit_yuan = Decimal(daily_limit_fen) / 100
    data = get_vectorstore().get(
        where={"filename": "差旅报销细则.pdf"},
        include=["documents", "metadatas"],
    )

    for chunk_id, content, metadata in zip(
        data["ids"], data["documents"] or [], data["metadatas"] or []
    ):
        if not content:
            continue
        # 表格分块的末行保存各列。两项必须出现在同一行，才能作为这条住宿限额的依据。
        cells = {cell.strip() for cell in content.splitlines()[-1].split("|")}
        if {"费用项目: 住宿费/日", f"一线城市: {limit_yuan}"} <= cells:
            return {
                "index": 1,
                "chunk_id": chunk_id,
                "filename": metadata["filename"],
                "header": metadata.get("header", ""),
                "content": content,
            }

    return None
