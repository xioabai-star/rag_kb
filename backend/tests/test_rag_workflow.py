import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage

from app.infrastructure.checkpoints import open_checkpointer
from app.schemas.retrieval import RetrievedChunk
from app.services.rag.agent import RAGAgent
from app.services.rag.graph import build_graph


class StructuredModel:
    def __init__(self, schema, intent):
        self.schema = schema
        self.intent = intent

    async def ainvoke(self, prompt):
        return self.schema(intent=self.intent)


class AnswerModel:
    def __init__(self, intent="kb_question"):
        self.intent = intent

    def with_structured_output(self, schema):
        return StructuredModel(schema, self.intent)

    async def ainvoke(self, messages):
        return AIMessage(content="住宿费按制度报销。[1]")


class Retriever:
    def __init__(self, chunks):
        self.chunks = chunks

    def retrieve(self, question):
        return self.chunks


class StreamGraph:
    async def astream(self, inputs, **kwargs):
        for token, node in [
            (AIMessageChunk(content="内部路由"), "route_intent"),
            (AIMessageChunk(content="回答"), "generate"),
            (AIMessage(content="回答"), "generate"),
        ]:
            yield {"type": "messages", "data": (token, {"langgraph_node": node})}
        yield {
            "type": "updates",
            "data": {"generate": {"status": "ok", "references": [{"index": 1}]}},
        }


class RagWorkflowTest(unittest.IsolatedAsyncioTestCase):
    async def test_answer_references_and_state_survive_checkpoint_reopen(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "graph.db"
            chunk = RetrievedChunk(
                "chunk-1",
                "每晚住宿费限额500元。",
                0.9,
                {"filename": "制度.md", "header": "住宿费"},
            )
            connection, checkpointer = await open_checkpointer(path)
            config = {"configurable": {"thread_id": "persisted-conversation"}}
            try:
                graph = build_graph(Retriever([chunk]), checkpointer)
                with patch("app.services.rag.nodes.llm", AnswerModel()):
                    result = await graph.ainvoke(
                        {
                            "messages": [HumanMessage(content="住宿标准？")],
                            "user_id": "alice",
                            "reimbursement_info": {"city": "上海"},
                        },
                        config,
                    )
                self.assertEqual(result["status"], "ok")
                self.assertEqual(result["references"][0]["filename"], "制度.md")
            finally:
                await connection.close()

            connection, checkpointer = await open_checkpointer(path)
            try:
                restored_graph = build_graph(Retriever([]), checkpointer)
                snapshot = await restored_graph.aget_state(config)
                self.assertEqual(len(snapshot.values["messages"]), 2)
                self.assertIsInstance(snapshot.values["docs"][0], RetrievedChunk)
                self.assertEqual(
                    snapshot.values["reimbursement_info"], {"city": "上海"}
                )
            finally:
                await connection.close()

    async def test_empty_retrieval_uses_no_info_branch(self):
        graph = build_graph(Retriever([]))
        with patch("app.services.rag.nodes.llm", AnswerModel()):
            result = await graph.ainvoke(
                {"messages": [HumanMessage(content="未知制度？")]}
            )
        self.assertEqual(result["status"], "no_info")
        self.assertEqual(result["references"], [])
        self.assertTrue(result["answer"])

    async def test_small_talk_has_no_document_references(self):
        graph = build_graph(Retriever([]))
        with patch("app.services.rag.nodes.llm", AnswerModel("chitchat")):
            result = await graph.ainvoke({"messages": [HumanMessage(content="你好")]})
        self.assertEqual(result["status"], "chitchat")
        self.assertEqual(result["references"], [])

    async def test_stream_returns_structured_events_and_filters_internal_tokens(self):
        agent = RAGAgent()
        agent.graph = StreamGraph()
        events = [
            event async for event in agent.stream_events("thread-1", "问题", "alice")
        ]
        self.assertEqual(
            [
                event["data"]["content"]
                for event in events
                if event["event"] == "message"
            ],
            ["回答"],
        )
        self.assertEqual(events[-1]["event"], "done")
        self.assertEqual(events[-1]["data"]["content"], "回答")
        self.assertEqual(events[-1]["data"]["references"], [{"index": 1}])
