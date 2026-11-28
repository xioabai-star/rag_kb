# AGENTS.md —— RAG 企业知识库问答系统

## 项目定位

Python/FastAPI + LangGraph 后端，Vue 3/Vite 前端。核心能力：企业文档问答、混合检索与本地精排、多轮会话持久化、SSE 流式，以及报销业务和高德 MCP 工具。

## 工程目录与职责

- `frontend/src/`：页面、组件、HTTP/SSE 客户端。
- `backend/src/app/api/`：路由、HTTP 身份依赖、业务错误映射与 SSE 编码。
- `backend/src/app/schemas/`：请求结构、图状态、结构化抽参及检索结果。
- `backend/src/app/services/rag/`：图装配、节点、检索、文档入库流程。
- `backend/src/app/services/reimbursement/`：信息收集、住宿费用规则与草稿业务。
- `backend/src/app/services/{auth,chat,sessions}.py`：账号、聊天轮次和会话归属处理。
- `backend/src/app/repositories/`：用户、会话、报销 SQL 与文档登记 JSON 读写。
- `backend/src/app/infrastructure/`：数据库连接、checkpointer、LLM、embedding、向量库、BM25、精排、文档加载器与 MCP 客户端。
- `backend/src/app/tools/`：Agent 工具分发与参数适配，调用业务服务。
- `backend/src/app/bootstrap.py`：依赖装配与生命周期；`main.py`：FastAPI 入口。
- `backend/tests/`：自动化测试与 `test_chat_e2e.py` 真实服务验证。
- `backend/scripts/`：演示文档生成、数据准备、评测和诊断脚本。

后端包名为 `app`，通过 `backend/pyproject.toml` 的 src 包发现安装。路由调用服务，服务组织业务并调用仓储和基础设施；共享数据结构位于 schemas。

## 常用命令

后端命令在 `D:/code/rag_kb/backend` 执行：

```bash
uv sync
uv run uvicorn app.main:app --host 127.0.0.1 --port 8002 --reload
uv run python -m unittest discover -s tests -v
uv run python scripts/generate_sample_docs.py
uv run python scripts/upload_demo_docs.py
uv run python tests/test_chat_e2e.py
uv run python scripts/seed_demo_business_data.py
uv run python scripts/probe_tool_e2e.py
```

聊天 E2E 需要已启动的后端与完成入库的语料。数据种子脚本需要已注册的 admin；MCP 联调需要 `AMAP_KEY`。

前端命令在 `D:/code/rag_kb/frontend` 执行：

```bash
npm install
npm run dev
npm run build
```

Vite 开发端口 5173，`/api` 代理到后端 8002。生产产物为 `frontend/dist/`，由 FastAPI 托管。

## 配置与运行时数据

- Windows；Git Bash 路径为 `/d/code/rag_kb`。Python 依赖与锁文件位于 `backend/`，由 uv 管理。
- `config.py` 在读取配置前加载环境：已有环境变量优先，其次 `backend/.env`，再次仓库根目录 `.env`。密钥文件保持本地。
- `config.BASE_DIR` 默认是仓库根目录，可通过 `RAG_BASE_DIR` 覆盖。`db/` 保存会话数据库、上传文件和文档登记；`data/` 保存 Chroma/BM25；演示文档在 `sample_docs/`；评测输入/输出在 `eval/`、`eval_out/`。
- 精排模型默认 `D:/code/ai_demo/models/Qwen3-Reranker-0.6B`，可用环境变量覆盖。ONNX 路径与后端选择见 `config.py`。
- PDF 默认 MinerU 云端 OCR，可配置 `PDF_MODE=pypdf`。

## 架构契约

- LangGraph 显式编排：意图路由后进入闲聊、知识库或工具分支；检索为空进入固定兜底。图结构在 `services/rag/graph.py`，节点在 `nodes.py`，状态在 `schemas/agent.py`。
- 混合检索：Chroma + BM25 → RRF → 本地精排。参数以 `config.RetrievalConfig` 为准。
- Chroma 是索引语料事实源；增删文档后由 DocumentManager 重建 BM25。
- 同步检索、精排和入库库调用通过 `asyncio.to_thread` 执行。
- 会话采用 checkpointer 消息状态与 sessions 元数据双存储；会话服务负责归属检查和级联删除。checkpointer 保留已存检索类型路径的读取适配。
- 上下文使用最近 `HISTORY_WINDOW` 轮；总结压缩列入后续规划。
- 图执行返回结构化事件，路由层编码 SSE；对外事件类型为 session/status/message/references/done/error。
- 上传立即返回 processing，后台完成解析、分块、写向量、重建 BM25；失败回滚并登记 failed。文档登记读写由 DocumentRepository 负责。
- 模型负责意图选择、抽参和解释；代码负责调度、费用规则与业务写入。报销按服务端 user_id 过滤。
- 高德 MCP 采用懒加载、复用和连接失效后重建，路线执行两次地理编码后接公交规划；应用关闭时释放客户端与文档后台任务。

## 会话延续

在仓库根目录 `D:/code/rag_kb` 使用 `Codex --continue`，跨目录使用 `Codex --resume`。项目功能与设计说明见根目录 README。
