"""简化日志配置：全局 logger，输出到标准输出。"""

import logging
import sys
import re
from contextvars import ContextVar
from time import perf_counter
from uuid import uuid4

trace_id = ContextVar("trace_id", default="-")


class _RedactMapKey(logging.Formatter):
    def format(self, record):
        return re.sub(r"(?i)([?&]key=)[^&\s\"']+", r"\1[redacted]", super().format(record))


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    stream=sys.stdout,
)

logger = logging.getLogger("rag_kb")

for handler in logging.getLogger().handlers:
    handler.setFormatter(_RedactMapKey("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"))


class RequestTrace:
    """在整个 HTTP 响应期间传递请求编号，使 SSE 流和工具日志能按同一编号查询。"""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)
        start = perf_counter()
        request_id = uuid4().hex
        token = trace_id.set(request_id)
        status = 500

        async def send_response(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [*message.get("headers", []), (b"x-trace-id", request_id.encode())]
            await send(message)

        try:
            await self.app(scope, receive, send_response)
        finally:
            route = getattr(scope.get("route"), "path", "-")
            logger.info("trace_id=%s method=%s route=%s task_id=%s status=%d elapsed_ms=%.0f",
                        request_id, scope["method"], route, scope.get("path_params", {}).get("task_id", "-"),
                        status, (perf_counter() - start) * 1000)
            trace_id.reset(token)
