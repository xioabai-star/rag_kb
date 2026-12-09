"""高德只读 MCP 工具。复用连接，在限定时间内重试一次传输故障。"""
import asyncio
import json
import logging
from time import perf_counter

from anyio import BrokenResourceError, ClosedResourceError, EndOfStream
from httpx2 import HTTPStatusError, TransportError
from mcp.client.client import Client

from app import config
from app.infrastructure.logger import trace_id

logger = logging.getLogger(__name__)
AMAP_MCP_URL = "https://mcp.amap.com/mcp?key={key}"


class MapError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _retryable(error: Exception) -> bool:
    if isinstance(error, ExceptionGroup):
        return all(_retryable(item) for item in error.exceptions)
    if isinstance(error, HTTPStatusError):
        return error.response.status_code in (408, 429) or error.response.status_code >= 500
    return isinstance(error, (OSError, TransportError, EndOfStream, BrokenResourceError, ClosedResourceError))


class AmapTools:
    """单次预算覆盖建连和一次工具调用，整链预算还包括排队、重试及两次地理编码。"""
    call_timeout = 8
    chain_timeout = 25

    def __init__(self):
        self._lock = asyncio.Lock()
        self._owner = None
        self._ready = None

    async def _own_session(self, ready):
        # MCP 的异步上下文必须由同一个任务打开和关闭。
        try:
            async with Client(AMAP_MCP_URL.format(key=config.AMAP_KEY), mode="legacy") as client:
                ready.set_result(client)
                await asyncio.Event().wait()
        except Exception as exc:
            if not ready.done():
                ready.set_exception(exc)

    async def _session(self):
        if self._owner is None or self._owner.done():
            self._ready = asyncio.get_running_loop().create_future()
            self._owner = asyncio.create_task(self._own_session(self._ready))
        return await asyncio.shield(self._ready)

    async def _discard_session(self):
        owner, self._owner = self._owner, None
        ready, self._ready = self._ready, None
        if owner is not None:
            owner.cancel()
            await asyncio.gather(owner, return_exceptions=True)
        if ready is not None and ready.done() and not ready.cancelled():
            ready.exception()

    async def aclose(self):
        async with self._lock:
            await self._discard_session()

    async def _call(self, name: str, arguments: dict) -> str:
        if not config.AMAP_KEY:
            raise MapError("map_config", "请配置 AMAP_KEY。")
        async with self._lock:
            for attempt in (1, 2):
                start = perf_counter()
                outcome = "ok"
                try:
                    async with asyncio.timeout(self.call_timeout):
                        client = await self._session()
                        result = await client.call_tool(name, arguments)
                    body = "\n".join(block.text for block in result.content if hasattr(block, "text"))
                    if result.is_error or not body:
                        raise MapError("map_result", "高德未返回可用结果，请核对地点。")
                    return body
                except MapError as exc:
                    outcome = exc.code
                    raise
                except asyncio.CancelledError:
                    outcome = "cancelled"
                    await self._discard_session()
                    raise
                except Exception as exc:
                    outcome = "map_timeout" if isinstance(exc, TimeoutError) else "map_transport"
                    await self._discard_session()
                    if attempt == 2 or not _retryable(exc):
                        raise MapError(outcome, "地图服务暂时不可用，请稍后重试。") from None
                finally:
                    logger.info("trace_id=%s tool=%s attempt=%d result=%s elapsed_ms=%.0f",
                                trace_id.get(), name, attempt, outcome, (perf_counter()-start)*1000)

    async def _geocode(self, address: str):
        raw = await self._call("maps_geo", {"address": address})
        try:
            place = json.loads(raw)["results"][0]
            location, city = place["location"], place.get("city") or place.get("province")
            if not location or not city:
                raise ValueError
            return location, city
        except (ValueError, TypeError, IndexError, KeyError, AttributeError):
            raise MapError("map_place", "未找到地点，请补充城市和地址。") from None

    async def route_plan(self, origin: str, destination: str) -> str:
        if not origin.strip() or not destination.strip():
            return "路线查询失败（map_input）：请补充起点和终点。"
        try:
            async with asyncio.timeout(self.chain_timeout):
                start, city = await self._geocode(origin)
                end, cityd = await self._geocode(destination)
                plan = await self._call("maps_direction_transit_integrated", {
                    "origin": start, "destination": end, "city": city, "cityd": cityd,
                })
                return f"起点：{origin}（{start}）\n终点：{destination}（{end}）\n路线规划：\n{plan}"
        except TimeoutError:
            return "路线查询失败（map_timeout）：路线规划超时，请稍后重试。"
        except MapError as exc:
            return f"路线查询失败（{exc.code}）：{exc}"

    async def weather(self, city: str) -> str:
        if not city.strip():
            return "天气查询失败（map_input）：请补充城市。"
        try:
            async with asyncio.timeout(self.chain_timeout):
                return await self._call("maps_weather", {"city": city})
        except TimeoutError:
            return "天气查询失败（map_timeout）：天气查询超时，请稍后重试。"
        except MapError as exc:
            return f"天气查询失败（{exc.code}）：{exc}"


_instance = AmapTools()


def get_amap_tools() -> AmapTools:
    return _instance
