"""单轮图执行的节点耗时和模型用量。"""
from time import perf_counter

from langchain_core.callbacks import BaseCallbackHandler

from app.infrastructure.logger import logger


class TurnMetrics(BaseCallbackHandler):
    run_inline = True

    def __init__(self, request_id):
        self.request_id = request_id
        self.nodes = {}
        self.model_calls = 0
        self.usage_reports = 0
        self.tokens = 0

    def on_chain_start(self, serialized, inputs, *, run_id, metadata=None, name=None, **kwargs):
        if name and (metadata or {}).get("langgraph_node") == name:
            self.nodes[run_id] = (name, perf_counter())

    def _finish_node(self, run_id, result):
        node = self.nodes.pop(run_id, None)
        if node:
            name, start = node
            logger.info("trace_id=%s node=%s result=%s elapsed_ms=%.1f",
                        self.request_id, name, result, (perf_counter() - start) * 1000)

    def on_chain_end(self, outputs, *, run_id, **kwargs):
        self._finish_node(run_id, "ok")

    def on_chain_error(self, error, *, run_id, **kwargs):
        self._finish_node(run_id, "error")

    def on_chat_model_start(self, serialized, messages, **kwargs):
        self.model_calls += 1

    def on_llm_end(self, response, **kwargs):
        for group in response.generations:
            for generation in group[:1]:
                usage = getattr(getattr(generation, "message", None), "usage_metadata", None)
                if usage and "total_tokens" in usage:
                    self.usage_reports += 1
                    self.tokens += usage["total_tokens"]
