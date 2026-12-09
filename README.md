# RAG 企业知识库问答系统

基于 **LangGraph 显式 StateGraph 编排**的企业知识库智能问答系统：上传企业文档（PDF / Word / Markdown），即可用自然语言查询制度、流程、产品信息。支持多轮对话、引用溯源、流式输出（SSE）。

---

## 一、系统简介

| 能力 | 说明 |
|------|------|
| 文档入库 | 上传 md/txt/pdf/docx，后台异步解析（MinerU 支持扫描件 OCR）、分块、向量化 |
| 混合检索 | 稠密（Chroma + DashScope embedding）+ 稀疏（BM25 + jieba 中文分词）→ RRF 融合 → 本地精排（Qwen3-Reranker-0.6B） |
| Agent 编排 | LangGraph 显式图：意图路由 → 查询改写/工具调度 → 检索或工具 → 生成/兜底 |
| 工具调用 | 报销业务数据查询 + 高德 MCP 天气/路线，按 user_id 隔离业务数据 |
| 住宿报销 | 多轮补参、制度校验、草稿修改与取消、人工确认、正式单据查询 |
| 多轮对话 | AsyncSqliteSaver checkpointer 持久化会话，滑动窗口剪枝上下文 |
| 引用溯源 | 回答标注 [n]，可展开查看来源文档、章节与原文片段 |
| 流式输出 | SSE 协议打字机效果，前端 Vue 3 + Vite |

## 二、项目结构与架构

```text
rag_kb/
├── frontend/                         Vue 3 + Vite
│   ├── src/                          页面、组件、API 与 SSE 客户端
│   └── dist/                         生产构建产物
├── backend/
│   ├── src/app/
│   │   ├── router.py                 挂载各业务路由
│   │   ├── routers/                  HTTP 路由、身份依赖、SSE 编码
│   │   ├── schemas/                  请求、图状态与检索结果结构
│   │   ├── services/
│   │   │   ├── rag/                  图装配、节点、检索、入库编排
│   │   │   └── reimbursement/        信息收集、费用规则、草稿业务
│   │   ├── repositories/             用户、会话、报销和文档登记读写
│   │   ├── infrastructure/           SQLite、checkpointer、LLM、Chroma、BM25、精排、MCP
│   │   ├── tools/                    Agent 工具分发与参数适配
│   │   ├── bootstrap.py              依赖装配与资源生命周期
│   │   ├── config.py                 配置与绝对路径
│   │   └── main.py                   FastAPI 入口
│   ├── tests/                        自动化测试与聊天 E2E
│   ├── scripts/                      演示数据、评测与诊断脚本
│   ├── pyproject.toml
│   └── uv.lock
├── sample_docs/                      演示知识库文档
├── eval/                             检索与生成评测集
├── db/                               会话数据库与上传文档
└── data/                             Chroma 与 BM25 索引
```

```mermaid
flowchart TD
    Web[Vue 前端] -->|HTTP / SSE| API[FastAPI 路由]
    API --> Services[认证、会话与聊天服务]
    API --> Documents[文档入库服务]
    Services --> Graph[LangGraph 问答编排]
    Graph --> Retrieval[混合检索与回答生成]
    Graph --> Tools[Agent 工具分发]
    Graph -->|补齐字段，创建草稿| Reimbursement
    API -->|查看、修改、取消或确认| Reimbursement
    Tools --> Reimbursement[报销业务服务]
    Tools --> MCP[高德 MCP 客户端]
    Services --> Repositories[数据仓储]
    Reimbursement --> Repositories
    Repositories --> SQLite[(SQLite)]
    Graph --> Checkpoint[持久化 checkpointer]
    Checkpoint --> SQLite
    Documents --> Index[Chroma / BM25]
    Retrieval --> Index
```

路由处理 HTTP 协议，服务组织业务流程，仓储负责持久化，基础设施提供模型、索引和外部客户端。`bootstrap.py` 集中装配依赖。图执行产生结构化应用事件，由路由层编码为 SSE。

以上海住宿报销为例，用户分三轮给出城市、两晚费用、日期与事由。图在同一会话里合并字段。报销服务逐晚核对限额并附制度出处，前端凭任务编号读取草稿。用户确认后，SQLite 在同一事务中写入正式单据、任务状态和提交回执。刷新页面或重启进程后，可以凭原任务编号继续。相同确认请求重发时返回原单号。[验收报告、演示视频与复现命令](delivery/README.md)

## 三、技术栈

- **语言/框架**：Python 3.12 · FastAPI · Uvicorn
- **Agent 编排**：LangGraph（显式 StateGraph，非 create_agent）
- **LLM 组件**：LangChain · DeepSeek（deepseek-chat 生成）· DashScope text-embedding-v3（向量化）
- **检索**：Chroma（稠密）· bm25s + jieba（稀疏）· Qwen3-Reranker-0.6B（本地精排，CPU）
- **文档解析**：MinerU（复杂 PDF/扫描件/Word，云端 OCR）· PyPDFLoader（快速模式）
- **持久化**：AsyncSqliteSaver（会话状态）· aiosqlite（业务表）· 侧车 JSON（文档登记）
- **前端**：Vue 3 + Vite（3 组件 + 1 SSE composable）

## 四、核心设计

### 1. 显式 StateGraph 编排
RAG 流水线有**明确、固定的执行顺序**（检索 → 生成），且需要精确控制分支（意图路由、无结果兜底）。显式图让节点、边和条件分支都可以独立调试与测试。工具调用也由确定的节点调度，避免给固定流程增加不必要的循环和延迟。

### 2. 混合检索与 RRF 融合
- 稠密（Chroma 语义向量）理解"意思相近"，但**不擅长精确匹配**：专有名词、编号（"HR-2024-007"）、缩写（"五险一金"）容易漏召回；
- 稀疏（BM25 关键词）精确匹配好，但**不懂语义**："如何请假" 匹配不到"休假申请"。
两者互补，融合后召回更全。
- **RRF 不需要训练**：只依赖两个列表的排名，公式 `score(d) = Σ 1/(k + rank)`（k=60）。加权平均需要归一化分数，但稠密（余弦相似度）和稀疏（BM25 分数）的**分布形态完全不同**（一个是 [0,1]，一个无上限），归一化会扭曲信息且权重需要调参/训练；RRF 只比排名，天然鲁棒、零训练。

### 3. 本地精排
向量检索是"粗筛"（一阶段），计算快但精度有限。CrossEncoder 把 (query, 文档) **拼接输入模型**做精确打分，精度显著高于双塔式的向量检索，是 RAG 提升答案质量最有效的手段之一。只对 RRF 融合后的 15 个候选精排，计算量可控（CPU 约 1~3 秒）。本地部署还有数据合规优势：**文档内容不离开内网**。

### 4. 意图路由
`route_intent` 识别四种意图。知识库提问进入检索，闲聊直接生成回答，个人报销查询、天气和路线进入工具分发。住宿报销申请进入 `reimbursement_apply` 分支，图根据已收集字段决定追问或创建草稿。

### 5. 多轮对话与上下文管理
- 持久化：AsyncSqliteSaver checkpointer 按 `thread_id` 存取消息状态，图运行时自动续接历史；
- 上下文管理 v1：**滑动窗口剪枝**，只把最近 N 轮（N=6）消息送入 LLM，`messages[-N*2:]`；
- v1.1 规划：**总结压缩**——独立 `summary` 字段 + 增量更新（新轮次结束时把新内容追加进 summary），超窗时用 `RemoveMessage` 移除旧消息并把 summary 作为首条消息注入。剪枝简单但丢失早期关键信息；总结保信息但多一次 LLM 调用，先剪枝后总结是渐进式迭代。

### 6. 引用溯源
生成节点的 prompt 中把每个检索块编号为 `[n] 来源:{filename} {header}\n{content}`，要求模型回答中标注 [n]；节点的返回值带上 `references` 表（编号、chunk_id、文件名、章节标题、原文片段），随 SSE 事件推给前端展示，便于核对答案来源。

### 7. 无依据回答的处理
1. **检索为空 → 走 generate_no_info 兜底分支**，固定话术"知识库暂无相关内容"，绝不硬答（第一道防线，图结构保证）；
2. 系统提示词约束"只依据参考资料回答，禁止编造"；
3. 温度设 0.3（生成偏保守）；
4. 引用溯源让用户能核对来源（事后可查）；
5. RAGAS 评估：`eval/questions.json` 提供 50 题评估集，`backend/scripts/ragas_eval.py` 记录 Context Recall / Context Precision / Faithfulness / Answer Relevancy，用于回归验证。

### 8. 双索引一致性
**唯一事实源 = Chroma collection**。BM25 索引不自建语料，每次增删文档后由 DocumentManager 从 Chroma **全量重建**（全量重建对万级块以下规模成本可接受，换来逻辑简单、绝无脏索引）。重建期间检索读旧索引（先 build 后替换引用，Python 赋值原子），不中断服务。

### 9. 异步入库与失败回滚
MinerU 解析 PDF 可能分钟级，同步处理会阻塞 HTTP。设计：`ingest()` 落盘 + 登记 `processing` 状态 + `asyncio.create_task` 后台处理，**立即返回**；后台任务执行 加载→分块→写 Chroma→重建 BM25→标记 `ready`。任何一步失败 → `_fail_and_rollback`：删除已写入的向量块（不留半成品），标记 `failed` 并记录错误信息。侧车 `documents.json` 是文档登记表，前端轮询状态徽章（processing/ready/failed）。

### 10. SSE 流式响应
- 后端 `EventSourceResponse`：以 `stream_mode=["messages","updates"]` 驱动图执行，`messages` 流吐 token（打字机），`updates` 流在节点完成时推状态（意图/引用）；
- 前端 fetch + `ReadableStream` 手动拆帧：按 `\n\n` 分隔符解析 `event:`/`data:` 行，**半帧缓冲**处理网络分片（一帧被拆到两次 read）；
- 选 SSE 的理由：单向推送足够（用户→服务端走普通 POST），协议简单、自动重连、**标准 HTTP 兼容代理/负载均衡**；WebSocket 双向能力用不上，复杂度反而高。

## 五、快速开始

后端命令在 `backend/` 执行。首次配置时，将 `backend/.env.example` 复制为 `backend/.env` 并填写密钥。后端按顺序使用已有环境变量、`backend/.env`、仓库根目录 `.env`。

```bash
# 终端 1，从仓库根目录进入后端
cd backend
uv sync
uv run python scripts/generate_sample_docs.py
uv run uvicorn app.main:app --host 127.0.0.1 --port 8002 --reload
```

```bash
# 终端 2，从仓库根目录进入前端
cd frontend
npm install
npm run dev
```

打开 http://127.0.0.1:5173，上传 `sample_docs/` 下的文档并提问。演示文档使用自构造的“云帆科技”资料，覆盖考勤、请假、差旅、报销和信息安全制度。

自动化验证与演示数据准备（在 `backend/` 执行）：

```bash
uv run python -m unittest discover -s tests -v
uv run python scripts/upload_demo_docs.py
uv run python tests/test_chat_e2e.py
uv run python scripts/seed_demo_business_data.py
```

聊天 E2E 需要启动后端并完成文档入库。高德 MCP 联调使用 `uv run python scripts/probe_tool_e2e.py`，需要配置 `AMAP_KEY`。

前端生产构建：在 `frontend/` 执行 `npm run build`，产物位于 `frontend/dist/`，FastAPI 启动时从该目录托管页面。当前项目支持本地运行演示，Docker/Nginx 公网部署列入后续规划。

运行时数据仍位于仓库根目录的 `db/`、`data/`、`eval_out/`，配置路径由仓库位置派生，支持使用 `RAG_BASE_DIR` 指定数据根目录。已有 SQLite 会话中的检索结果类型路径由 checkpointer 读取适配处理。

## 六、功能体验

1. **上传 3 类文档**：员工手册.md / 差旅报销制度.pdf / 产品操作指南.docx → 状态转 ready
2. **知识库问答**："报销时限是多久？" → 命中差旅制度，带 [1] 引用 → 展开看来源
3. **多轮对话**：追问"那发票丢了怎么办？" → 查询改写生效（指代消解）
4. **闲聊分流**："你好" → 走 chitchat，不检索
5. **防幻觉**："公司今年的年度目标是什么？" → 知识库无此内容 → no_info 兜底
6. **会话管理**：新建会话 → 历史隔离；删除会话 → 双存储级联清除
7. **换主题检索**："年假标准" → 命中员工手册

## 七、后续规划（迭代路线）

- [x] RAGAS 评估（50 题）量化检索与生成质量
- [x] JWT 用户认证与会话/业务数据隔离
- [x] 报销查询工具与高德 MCP 天气/路线工具
- [ ] 上下文总结压缩（summary 字段 + RemoveMessage，替换 v1 剪枝）
- [ ] 文档更新（同 doc_id 覆盖重传，增量更新向量与索引）
- [ ] 会话流式保存（回答完整入库，刷新页面历史完整可读）
- [ ] 部署：Docker 化 + Nginx（静态 + 反向代理）

## 八、API 一览

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | /api/v1/documents/upload | 上传文档（multipart），立即返回 |
| GET | /api/v1/documents | 文档列表（含状态/块数） |
| DELETE | /api/v1/documents/{doc_id} | 删除文档（级联清索引） |
| POST | /api/v1/chat/stream | 流式问答（SSE） |
| GET | /api/v1/sessions | 会话列表 |
| GET | /api/v1/sessions/{thread_id}/messages | 会话历史 |
| DELETE | /api/v1/sessions/{thread_id} | 删除会话（双存储级联） |
| GET | /api/v1/health | 健康检查 |
| GET / PUT | /api/v1/reimbursement/drafts/{task_id} | 查看草稿或按版本修改 |
| POST | /api/v1/reimbursement/drafts/{task_id}/confirm | 确认当前版本，返回正式单号 |
| POST | /api/v1/reimbursement/drafts/{task_id}/cancel | 取消当前版本的草稿 |
| GET | /api/v1/reimbursement/claims/{claim_id} | 按登录用户查看正式单据 |

## 九、安全与工程实践

- `.env` 密钥绝不入库（.gitignore 排除），`uv.lock` 锁定依赖版本；
- 检索与入库全部 `asyncio.to_thread`，事件循环零阻塞；
- 上传文件名消毒（`Path(filename).name` 防路径穿越）；
- 文档解析失败自动回滚，不留脏数据；
- 原子写入（BM25 索引临时文件 + rename），崩溃不损坏。
