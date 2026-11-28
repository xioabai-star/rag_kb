"""文档登记表的 JSON 读写与线程同步。"""

import json
import threading
from dataclasses import asdict
from pathlib import Path

from app.schemas.documents import DocumentRecord


class DocumentRepository:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()

    def _read(self) -> list[dict]:
        if not self.path.exists():
            return []
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _write(self, records: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8"
        )

    def list(self) -> list[DocumentRecord]:
        with self._lock:
            return [DocumentRecord(**record) for record in self._read()]

    def get(self, doc_id: str) -> DocumentRecord | None:
        with self._lock:
            for record in self._read():
                if record["doc_id"] == doc_id:
                    return DocumentRecord(**record)
        return None

    def save(self, record: DocumentRecord) -> None:
        with self._lock:
            records = [row for row in self._read() if row["doc_id"] != record.doc_id]
            records.append(asdict(record))
            self._write(records)

    def delete(self, doc_id: str) -> None:
        with self._lock:
            self._write([row for row in self._read() if row["doc_id"] != doc_id])
