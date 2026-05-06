# xico 智能体服务

xico 是一个基于 FastAPI、DeepSeek OpenAI-compatible API 和 LangChain 的本地智能体服务。当前版本已经从最初的 demo 演进到带登录、会话、长期记忆、流式输出、工具调用、LangSmith 追踪和 SQLAlchemy 数据层的原型。

## 功能概览

- DeepSeek 模型调用，支持 `deepseek-v4-flash` 和 `deepseek-v4-pro`。
- SSE 流式输出，前端可以边生成边展示回答。
- DeepSeek thinking mode 展示，思考过程会进入前端折叠区域。
- 工具调用：`calculator`、`current_time`、`web_search`。
- Tavily 网页搜索，回答可携带来源链接。
- 用户注册、登录、登出和当前用户接口。
- 会话列表、消息持久化、会话删除。
- 长期记忆：用户说“记住：...”或“请记住：...”时写入记忆。
- SQLAlchemy ORM 数据层，默认 SQLite，生产可切 PostgreSQL。
- Alembic 数据库迁移。
- LangSmith 追踪模型调用、Agent 链路和工具调用。
- 管理员审计日志接口。

## 目录结构

```text
.
├── agent_demo.py              # Agent、DeepSeek 调用、工具定义和 LangSmith trace
├── web_demo.py                # FastAPI 应用入口
├── storage.py                 # SQLAlchemy ORM 模型和数据库访问层
├── api/
│   ├── routes/                # auth、sessions、memories、chat、admin 路由
│   ├── schemas.py             # 请求模型
│   ├── dependencies.py        # 登录态和权限依赖
│   ├── session_service.py     # 会话业务逻辑
│   ├── memory_service.py      # 记忆抽取逻辑
│   ├── agent_context.py       # Agent 上下文和 SSE 事件格式化
│   └── observability_service.py
├── alembic/                   # 数据库迁移脚本
├── frontend/                  # 原生 HTML/CSS/JS 前端
├── xico.db                    # 本地 SQLite 数据库
└── xico_enterprise_prd.md     # 企业级演进 PRD
```

## 安装依赖

```bash
cd /Users/lixun/Documents/github_code/agent集合/xico
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

如果你已经有 `.venv`，通常只需要：

```bash
.venv/bin/pip install -r requirements.txt
```

## 配置环境变量

复制配置模板：

```bash
cp .env.example .env
```

编辑 `.env`：

```bash
DEEPSEEK_API_KEY=你的 DeepSeek API Key
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-v4-flash
DEEPSEEK_THINKING=enabled
TAVILY_API_KEY=你的 Tavily API Key
DATABASE_URL=sqlite:///./xico.db
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=你的 LangSmith API Key
LANGSMITH_PROJECT=xico-dev
```

说明：

- `DEEPSEEK_THINKING=enabled` 时，后端会使用 DeepSeek 原生 OpenAI-compatible 循环，保留并回传 `reasoning_content`。
- `DEEPSEEK_THINKING=disabled` 时，后端会回退到 LangChain 通用 `create_agent` 流程，并显式关闭 DeepSeek thinking。
- `LANGSMITH_TRACING=true` 会把模型调用、Agent 链路和工具调用记录到 LangSmith。
- `.env` 包含密钥，不要提交到 Git。

## 启动服务

在控制台运行：

```bash
cd /Users/lixun/Documents/github_code/agent集合/xico
.venv/bin/uvicorn web_demo:app --host 127.0.0.1 --port 8000
```

也可以通过 Python 入口启动：

```bash
.venv/bin/python web_demo.py
```

浏览器访问：

```text
http://127.0.0.1:8000
```

停止服务按 `Ctrl + C`。

## 数据库

默认使用本地 SQLite：

```bash
DATABASE_URL=sqlite:///./xico.db
```

数据库结构由 Alembic 管理：

```bash
.venv/bin/alembic upgrade head
```

生产或准生产环境可以切换到 PostgreSQL：

```bash
DATABASE_URL=postgresql+psycopg://xico:password@127.0.0.1:5432/xico
```

当前核心表包括：

- `users`
- `auth_sessions`
- `chat_sessions`
- `chat_messages`
- `memories`
- `tool_calls`
- `model_calls`
- `audit_logs`

默认首个注册用户会成为 `admin`，后续注册用户为普通 `user`。

## API 概览

- `POST /api/auth/register`: 注册并登录。
- `POST /api/auth/login`: 登录。
- `POST /api/auth/logout`: 登出。
- `GET /api/auth/me`: 当前用户。
- `GET /api/sessions`: 会话列表。
- `POST /api/sessions`: 创建会话。
- `GET /api/sessions/{session_id}/messages`: 会话消息。
- `DELETE /api/sessions/{session_id}`: 删除会话。
- `GET /api/memories`: 用户记忆。
- `POST /api/memories`: 新增记忆。
- `POST /api/chat`: 非流式对话。
- `POST /api/chat/stream`: SSE 流式对话。
- `GET /api/admin/audit-logs`: 管理员审计日志。

## LangSmith

LangSmith 用来观察和调试 LLM/Agent 应用。配置下面三项后：

```bash
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=你的 LangSmith API Key
LANGSMITH_PROJECT=xico-dev
```

你可以在 LangSmith 控制台看到：

- 每次模型调用的输入、输出、耗时和错误。
- Agent 调用工具的参数和返回结果。
- DeepSeek thinking agent 的完整链路。
- 后续评估、回归测试和线上排障所需的 trace。

如果使用 EU 区或自托管 LangSmith，还需要配置对应的 `LANGSMITH_ENDPOINT`。

## 前端

前端位于 `frontend/`，使用原生 HTML/CSS/JS。当前提供：

- 登录/注册界面。
- 会话列表和历史消息。
- 流式回答展示。
- 思考过程折叠展示。
- 工具调用展示。
- 网页搜索开关。
- Flash/Pro 模型切换。

## 当前开发状态

已完成或基本完成：

- FastAPI 应用拆分为路由和 service 模块。
- SQLAlchemy 数据层和 Alembic 迁移脚本。
- SQLite 本地默认运行，PostgreSQL 连接配置已预留。
- 登录、会话、消息、记忆基础能力。
- DeepSeek thinking mode 原生调用路径。
- LangSmith trace 接入。
- 管理员角色和审计日志查询基础能力。

仍待完善：

- `.gitignore` 和缓存文件清理。
- 自动化测试。
- 会话重命名、停止生成、重新生成。
- 记忆编辑和删除。
- 工具调用日志完整落库。
- 管理后台页面。
- Dockerfile、docker-compose 和生产部署配置。

## 参考

- DeepSeek API Docs: https://api-docs.deepseek.com/
- LangChain Agents Docs: https://docs.langchain.com/oss/python/langchain/agents
- LangSmith Docs: https://docs.langchain.com/langsmith/
