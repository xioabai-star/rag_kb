# RAG 知识库后端

FastAPI 应用采用 Python src 布局，包名为 `app`。

在本目录安装依赖并启动：

```bash
uv sync
uv run uvicorn app.main:app --host 127.0.0.1 --port 8002 --reload
```

运行自动化测试：

```bash
uv run python -m unittest discover -s tests -v
```

环境变量示例见 `.env.example`，完整架构、数据准备和前端启动说明见 [项目说明](../README.md)。
