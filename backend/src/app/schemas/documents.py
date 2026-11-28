"""文档登记记录。"""

from dataclasses import dataclass


@dataclass
class DocumentRecord:
    """文档登记记录（侧车 documents.json 的一行）。"""

    doc_id: str
    filename: str
    size: int
    status: str  # "processing" | "ready" | "failed"
    error: str | None = None
    uploaded_at: str = ""
    chunk_count: int = 0
