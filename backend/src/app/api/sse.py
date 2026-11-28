"""将应用事件编码为 SSE 响应。"""

import json
from collections.abc import AsyncIterator

from fastapi.responses import StreamingResponse


def event_response(events: AsyncIterator[dict]) -> StreamingResponse:
    async def stream():
        async for event in events:
            data = json.dumps(event["data"], ensure_ascii=False)
            yield f"event: {event['event']}\ndata: {data}\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
