"""检索结果的数据结构。"""

from dataclasses import dataclass


@dataclass
class RetrievedChunk:
    """检索结果单元：原文 + 精排分数 + 来源元数据（供引用溯源）。"""

    chunk_id: str
    content: str
    score: float
    metadata: dict  # 含 doc_id / filename / header / chunk_index
