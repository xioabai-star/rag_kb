"""以固定抽参样本和演示制度，在临时数据库中运行报销图并跨进程确认。"""
import argparse
import asyncio
import json
import logging
import math
import os
import platform
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

USER = "workflow-demo"
THREAD = "shanghai-demo"
MESSAGES = [
    "帮我报销上海的住宿费",
    "两晚，每晚490元",
    "2026年11月27日入住，2026年11月29日退房，出差事由是调试设备。",
]


def configure_offline_demo():
    os.environ["DEEPSEEK_API_KEY"] = "offline-demo"
    for name in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2"):
        os.environ[name] = "false"


class DemoModel:
    def with_structured_output(self, schema):
        from langchain_core.runnables import RunnableLambda
        from app.schemas.agent import RouteIntent

        def extract(prompt):
            if schema is RouteIntent:
                return schema(intent="reimbursement_apply")
            samples = [
                {"city": "上海"},
                {"nightly_amounts_yuan": ["490", "490"]},
                {"check_in_date": "2026-11-27", "check_out_date": "2026-11-29", "reason": "调试设备"},
            ]
            return schema(**samples[MESSAGES.index(prompt[-1].content)])
        return RunnableLambda(extract)


def demo_reference(rule_id, limit_fen):
    path = Path(__file__).resolve().parents[2] / "eval/kb_snapshot/差旅报销细则.txt"
    for index, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        fields = line.split()
        if fields[:2] == ["住宿费/日", str(limit_fen // 100)] and rule_id == "CW-2024-003":
            return dict(index=1, chunk_id=f"line-{index}", filename=path.name,
                        header="住宿费用标准", content=line)
    return None


async def collect(directory):
    from unittest.mock import patch
    from app.infrastructure.checkpoints import open_checkpointer
    from app.infrastructure.logger import logger, trace_id
    from app.repositories.reimbursement import ReimbursementStore
    from app.services.rag.agent import RAGAgent
    from app.services.rag.graph import build_graph

    turns = []
    class Capture(logging.Handler):
        def emit(self, record):
            if hasattr(record, "turn_metrics") and turns:
                turns[-1].update(record.turn_metrics)

    handler = Capture()
    logger.addHandler(handler)
    store = ReimbursementStore(directory / "business.db")
    agent = RAGAgent()
    try:
        await store.init()
        agent.conn, agent.checkpointer = await open_checkpointer(directory / "history.db")
        agent.graph = build_graph(None, agent.checkpointer)
        with (patch("app.services.rag.nodes.reimbursement_store", store),
              patch("app.services.rag.nodes.llm", DemoModel()),
              patch("app.services.reimbursement.service.find_lodging_policy_reference", demo_reference)):
            for message in MESSAGES:
                identifier = uuid4().hex
                trace_id.set(identifier)
                turn = dict(message=message, trace_id=identifier)
                turns.append(turn)
                async for event in agent.stream_events(THREAD, message, USER):
                    if event["event"] == "error":
                        raise RuntimeError("问答执行失败，请检查模型配置和日志。")
                    if event["event"] == "done":
                        turn.update(status=event["data"]["status"], answer=event["data"]["content"])
                        if "reimbursement_task_id" in event["data"]:
                            turn["task_id"] = event["data"]["reimbursement_task_id"]
        assert [t["status"] for t in turns] == ["collecting_info", "collecting_info", "draft_created"], turns
        task = await store.get_draft(USER, turns[-1]["task_id"])
        assert task["status"] == "awaiting_confirmation" and task["draft"]["amount_fen"] == 98000
        return dict(model="offline structured-output fixture", turns=turns, task=task)
    finally:
        logger.removeHandler(handler)
        await agent.close()
        await store.close()


async def confirm(directory, data):
    from app.infrastructure.checkpoints import open_checkpointer
    from app.repositories.reimbursement import ReimbursementStore
    from app.services.rag.agent import RAGAgent
    from app.services.rag.graph import build_graph
    from app.services.reimbursement.service import ReimbursementService

    store = ReimbursementStore(directory / "business.db")
    agent = RAGAgent()
    try:
        await store.init()
        agent.conn, agent.checkpointer = await open_checkpointer(directory / "history.db")
        agent.graph = build_graph(None, agent.checkpointer)
        history = (await agent.get_messages(THREAD))["messages"]
        task_id = history[-1]["reimbursement_task_id"]
        assert task_id == data["task"]["task_id"]
        service = ReimbursementService(store)
        task = await service.get_by_task_id(USER, task_id)
        key = str(uuid4())
        first = await service.confirm_draft(USER, task_id, task["draft_revision"], key)
        retry = await service.confirm_draft(USER, task_id, task["draft_revision"], key)
        assert first == retry
        rows = await store.list_by_user(USER)
        assert len(rows) == 1 and rows[0]["amount"] == 980
        return dict(recovered_messages=len(history), pending_status=task["status"],
                    first=first, retry=retry, claim_count=len(rows), claim=rows[0])
    finally:
        await agent.close()
        await store.close()


def serve_demo():
    from unittest.mock import patch
    import uvicorn
    from fastapi.staticfiles import StaticFiles

    configure_offline_demo()
    with TemporaryDirectory() as directory:
        os.environ["RAG_BASE_DIR"] = directory
        os.environ["JWT_SECRET"] = uuid4().hex
        from app.bootstrap import get_document_service, get_rag_agent
        from fastapi import HTTPException, Request
        from app.main import app
        from app.services.rag.graph import build_graph

        agent = get_rag_agent()
        class Documents:
            def list_documents(self):
                return []

        async def demo_documents(request: Request):
            if request.method != "GET":
                raise HTTPException(403, "演示环境使用固定制度样本。")
            return Documents()

        app.dependency_overrides[get_document_service] = demo_documents
        async def init_graph():
            agent.graph = build_graph(None, agent.checkpointer)

        dist = Path(__file__).resolve().parents[2] / "frontend/dist"
        app.mount("/", StaticFiles(directory=dist, html=True), name="demo-ui")
        with (patch.object(agent, "init_graph", init_graph),
              patch("app.services.rag.nodes.llm", DemoModel()),
              patch("app.services.reimbursement.service.find_lodging_policy_reference", demo_reference)):
            uvicorn.run(app, host="127.0.0.1", port=18743)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--serve", action="store_true", help="在 18743 端口运行隔离的三轮演示页面")
    parser.add_argument("--phase", choices=("collect", "confirm"))
    parser.add_argument("--directory", type=Path)
    args = parser.parse_args()
    if args.serve:
        return serve_demo()
    if args.phase:
        configure_offline_demo()
        from app.infrastructure.logger import logger
        logger.setLevel(logging.INFO)
        first_path = args.directory / "collect.json"
        operation = collect(args.directory) if args.phase == "collect" else confirm(
            args.directory, json.loads(first_path.read_text(encoding="utf-8")))
        result = asyncio.run(operation)
        (args.directory / f"{args.phase}.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        return
    with TemporaryDirectory() as tmp:
        directory = Path(tmp)
        for phase in ("collect", "confirm"):
            subprocess.run([sys.executable, "-X", "utf8", __file__, "--phase", phase,
                            "--directory", tmp], check=True, timeout=240)
        result = {phase: json.loads((directory / f"{phase}.json").read_text(encoding="utf-8"))
                  for phase in ("collect", "confirm")}
    turns = result["collect"]["turns"]
    elapsed = sorted(t["elapsed_ms"] for t in turns)
    result["performance"] = dict(samples=len(turns), concurrency=1, warmup=0, python=platform.python_version(),
                                 machine=platform.machine(), processor=platform.processor(),
                                 p50_ms=elapsed[math.ceil(len(elapsed)*0.5)-1],
                                 p95_ms=elapsed[math.ceil(len(elapsed)*0.95)-1])
    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(output + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
