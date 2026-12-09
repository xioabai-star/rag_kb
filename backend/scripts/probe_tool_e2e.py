"""联调真实高德天气和公交链，只输出工具名、状态和耗时。"""
import asyncio
import argparse
import json
import logging
from time import perf_counter
from pathlib import Path
from uuid import uuid4

from app.infrastructure.amap_tools import get_amap_tools
from app.infrastructure.logger import trace_id


def values_for(value, keys):
    if isinstance(value, list):
        for child in value:
            yield from values_for(child, keys)
    elif isinstance(value, dict):
        for key, child in value.items():
            if key in keys and isinstance(child, str) and child.strip():
                yield child
            yield from values_for(child, keys)


async def main(output=None):
    tools = get_amap_tools()
    rows = []
    try:
        for name in ("weather", "route"):
            identifier = uuid4().hex
            trace_id.set(identifier)
            started = perf_counter()
            if name == "weather":
                result = await tools.weather("北京")
            else:
                result = await tools.route_plan("北京市清华大学东南门", "北京市北京南站")
            try:
                payload = json.loads(result.split("路线规划：\n", 1)[-1])
            except ValueError:
                payload = {}
            if name == "weather":
                sample = next(values_for(payload, {"weather", "dayweather", "nightweather"}), "")
                ok = bool(sample) and "北京" in result
            else:
                sample = next(values_for(payload, {"name", "instruction"}), "")
                ok = bool(sample) and "路线规划：" in result
            row = dict(tool=name, ok=ok, trace_id=identifier,
                       elapsed_ms=round((perf_counter()-started)*1000), sample=sample[:100],
                       result="ok" if ok else result.split("：",1)[0][:55] if "失败（" in result else "unexpected_payload")
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False))
    finally:
        await tools.aclose()
    if output:
        output.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if all(row["ok"] for row in rows) else 1


if __name__ == "__main__":
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    raise SystemExit(asyncio.run(main(parser.parse_args().output)))
