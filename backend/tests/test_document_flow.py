import asyncio
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from langchain_core.documents import Document

from app.repositories.documents import DocumentRepository
from app.services.errors import InvalidInputError, NotFoundError
from app.services.rag.document_manager import DocumentManager


class TextLoader:
    def load(self, path):
        return [Document(page_content=path.read_text(encoding="utf-8"))]


class VectorIndex:
    def __init__(self):
        self.documents = {}

    def add_documents(self, documents, ids):
        self.documents.update(zip(ids, documents))

    def get(self, where, include):
        return {
            "ids": [
                key
                for key, doc in self.documents.items()
                if doc.metadata["doc_id"] == where["doc_id"]
            ]
        }

    def delete(self, ids):
        for key in ids:
            self.documents.pop(key)


class SparseIndex:
    def __init__(self):
        self.rebuilds = 0

    def rebuild_from_vectorstore(self, vectorstore):
        self.rebuilds += 1


class DocumentFlowTest(unittest.IsolatedAsyncioTestCase):
    async def test_upload_ready_persistence_and_delete(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            vectorstore, bm25 = VectorIndex(), SparseIndex()
            manager = DocumentManager(
                TextLoader(),
                vectorstore,
                bm25,
                root / "documents.json",
                root / "uploads",
            )
            try:
                record = await manager.ingest(
                    "制度.md", "# 住宿费\n每晚住宿费限额为500元。".encode()
                )
                self.assertEqual(record.status, "processing")

                async def wait_ready():
                    while manager.get_document(record.doc_id).status == "processing":
                        await asyncio.sleep(0.01)

                await asyncio.wait_for(wait_ready(), timeout=5)
                saved = DocumentRepository(root / "documents.json").get(record.doc_id)
                self.assertEqual(saved.status, "ready")
                self.assertGreater(saved.chunk_count, 0)
                self.assertTrue(vectorstore.documents)
                await manager.delete(record.doc_id)
                self.assertEqual(manager.list_documents(), [])
                self.assertEqual(vectorstore.documents, {})
                self.assertEqual(bm25.rebuilds, 2)
                with self.assertRaises(NotFoundError):
                    await manager.delete(record.doc_id)
            finally:
                await manager.aclose()

    async def test_unsupported_file_is_rejected(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            manager = DocumentManager(
                TextLoader(),
                VectorIndex(),
                SparseIndex(),
                root / "documents.json",
                root / "uploads",
            )
            with self.assertRaises(InvalidInputError):
                await manager.ingest("example.exe", b"invalid")
            self.assertEqual(manager.list_documents(), [])
