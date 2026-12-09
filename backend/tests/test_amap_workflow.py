import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.infrastructure import amap_tools


class MapWorkflowTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tools = amap_tools.AmapTools()
        self.enterContext(patch.object(amap_tools.config, "AMAP_KEY", "test"))
        self.factory = self.enterContext(patch.object(amap_tools, "Client"))
        self.client = self.factory.return_value.__aenter__.return_value
        self.client.call_tool = AsyncMock()
        self.addAsyncCleanup(self.tools.aclose)

    @staticmethod
    def reply(text):
        return SimpleNamespace(content=[SimpleNamespace(text=text)], is_error=False)

    async def test_weather_reuses_connection(self):
        self.client.call_tool.return_value = self.reply("北京 晴")
        for _ in range(2):
            self.assertEqual(await self.tools.weather("北京"), "北京 晴")
        self.factory.assert_called_once()
        self.client.call_tool.assert_awaited_with("maps_weather", {"city": "北京"})
        await self.tools.aclose()
        self.factory.return_value.__aexit__.assert_awaited_once()

    async def test_route_uses_both_geocodes(self):
        self.client.call_tool.side_effect = [
            self.reply('{"results":[{"location":"1,2","city":"北京"}]}'),
            self.reply('{"results":[{"location":"3,4","city":[],"province":"天津"}]}'),
            self.reply("公交路线"),
        ]
        self.assertIn("公交路线", await self.tools.route_plan("起点", "终点"))
        self.assertEqual([args.args for args in self.client.call_tool.await_args_list], [
            ("maps_geo", {"address": "起点"}), ("maps_geo", {"address": "终点"}),
            ("maps_direction_transit_integrated", {
                "origin": "1,2", "destination": "3,4", "city": "北京", "cityd": "天津"}),
        ])

    async def test_missing_or_unknown_address(self):
        self.assertIn("map_input", await self.tools.route_plan("", "北京"))
        self.client.call_tool.assert_not_awaited()
        self.client.call_tool.return_value = self.reply('{"results":[]}')
        self.assertIn("map_place", await self.tools.route_plan("未知地点", "北京"))
        self.assertEqual(self.client.call_tool.await_count, 1)

    async def test_timeout_then_reconnect(self):
        async def slow(*args):
            await asyncio.Event().wait()
        self.tools.call_timeout = 1
        self.client.call_tool.side_effect = slow
        self.assertIn("map_timeout", await self.tools.weather("北京"))
        self.assertEqual(self.client.call_tool.await_count, 2)
        self.client.call_tool.side_effect = None
        self.client.call_tool.return_value = self.reply("晴")
        self.assertEqual(await self.tools.weather("北京"), "晴")
        self.assertEqual(self.factory.call_count, 3)
