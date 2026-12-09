import unittest
from dataclasses import make_dataclass

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

from app.infrastructure.checkpoints import create_checkpoint_serializer
from app.schemas.retrieval import RetrievedChunk


class CheckpointCompatibilityTest(unittest.TestCase):
    def test_restores_retrieved_chunks_from_persisted_module_path(self):
        stored_type = make_dataclass(
            "RetrievedChunk",
            ["chunk_id", "content", "score", "metadata"],
        )
        # Python 3.12 在创建类时会用调用方模块覆盖 namespace 内的 __module__。
        stored_type.__module__ = "app.rag.hybrid_retriever"
        original = stored_type("chunk-1", "住宿费标准", 0.9, {"filename": "制度.md"})
        encoded = JsonPlusSerializer().dumps_typed({"docs": [original]})

        restored = create_checkpoint_serializer().loads_typed(encoded)

        self.assertIsInstance(restored["docs"][0], RetrievedChunk)
        self.assertEqual(restored["docs"][0].content, "住宿费标准")

    def test_round_trips_current_retrieval_results(self):
        serializer = create_checkpoint_serializer()
        original = RetrievedChunk("chunk-2", "报销时限", 0.8, {})
        self.assertEqual(
            serializer.loads_typed(serializer.dumps_typed(original)), original
        )
