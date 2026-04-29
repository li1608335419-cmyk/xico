# LangChain + DeepSeek 智能体 Demo

这是一个最小可运行的 LangChain 智能体示例，使用 DeepSeek 的 OpenAI 兼容 API，并给智能体挂了两个工具：

- `calculator`: 精确计算数学表达式
- `current_time`: 查询指定时区当前时间
- `web_search`: 使用 Tavily 查询互联网信息，并返回来源链接

## 1. 安装依赖

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 2. 配置 API Key

```bash
cp .env.example .env
```

然后编辑 `.env`：

```bash
DEEPSEEK_API_KEY=你的 DeepSeek API Key
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-v4-flash
DEEPSEEK_THINKING=enabled
TAVILY_API_KEY=你的 Tavily API Key
```

> 注意：DeepSeek V4 的 thinking mode 当前默认开启。thinking mode + tool calls 要求在工具调用过程中回传 `reasoning_content`，所以本 demo 在 `DEEPSEEK_THINKING=enabled` 时会使用 DeepSeek 原生 OpenAI-compatible 循环来保留该字段；如果设置为 `disabled`，则回退到 LangChain 通用 `create_agent` 流程。

## 3. 运行 demo

```bash
python agent_demo.py
```

也可以传入自己的问题：

```bash
python agent_demo.py "请查询 UTC 当前时间，并计算 sin(pi / 2) + 99"
```

## 4. 运行前端页面

```bash
python web_demo.py
```

打开浏览器访问：

```text
http://127.0.0.1:8000
```

前端页面位于 `frontend/`，通过 `web_demo.py` 提供的 `/api/chat` 接口调用当前 LangChain agent。
页面默认使用 `/api/chat/stream` 接口进行流式输出，浏览器会边接收边展示模型返回内容。

后端使用 FastAPI，也可以这样启动：

```bash
uvicorn web_demo:app --host 127.0.0.1 --port 8000
```

## 5. 登录、会话和记忆

当前版本使用本地 SQLite 数据库 `xico.db` 保存真实数据：

- 用户注册/登录：`/api/auth/register`、`/api/auth/login`
- 当前用户：`/api/auth/me`
- 会话列表：`/api/sessions`
- 会话消息：`/api/sessions/{session_id}/messages`
- 用户记忆：`/api/memories`

登录态保存在 HttpOnly Cookie 中。用户说“记住：...”或“请记住：...”时，后端会把第一句话写入长期记忆，并在后续对话中注入给模型使用。

页面右上角有“思考”开关：

- 关闭时：使用普通模式，只展示最终回答。
- 开启时：使用 DeepSeek thinking mode，后端会保留并回传 DeepSeek 返回的 `reasoning_content`，前端会把思考内容放进可折叠的“思考过程”区域。

页面右上角也提供模型切换：

- `Flash`: `deepseek-v4-flash`，默认模型，速度快、成本低。
- `Pro`: `deepseek-v4-pro`，适合更复杂的推理、编码和长上下文任务。

## 说明

DeepSeek 官方 API 文档说明它支持 OpenAI 兼容调用格式，因此这里使用 `langchain-openai` 的 `ChatOpenAI`，通过 `base_url=https://api.deepseek.com` 切到 DeepSeek 服务。

LangChain 1.x 推荐使用 `create_agent` 创建工具调用智能体。这个 demo 使用的接口包括：

- `langchain.agents.create_agent`
- `langchain_openai.ChatOpenAI`
- `langchain.tools.tool`
- `openai.OpenAI`

参考：

- DeepSeek API Docs: https://api-docs.deepseek.com/
- LangChain Agents Docs: https://docs.langchain.com/oss/python/langchain/agents
