# LangChain + DeepSeek 智能体 Demo

这是一个最小可运行的 LangChain 智能体示例，使用 DeepSeek 的 OpenAI 兼容 API，并给智能体挂了两个工具：

- `calculator`: 精确计算数学表达式
- `current_time`: 查询指定时区当前时间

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
```

> 注意：DeepSeek V4 的 thinking mode 当前默认开启。这个 demo 是 LangChain 通用工具调用智能体，因此代码里显式设置了 `extra_body={"thinking": {"type": "disabled"}}`，避免工具调用后出现 `reasoning_content must be passed back` 的 400 错误。

## 3. 运行 demo

```bash
python agent_demo.py
```

也可以传入自己的问题：

```bash
python agent_demo.py "请查询 UTC 当前时间，并计算 sin(pi / 2) + 99"
```

## 说明

DeepSeek 官方 API 文档说明它支持 OpenAI 兼容调用格式，因此这里使用 `langchain-openai` 的 `ChatOpenAI`，通过 `base_url=https://api.deepseek.com` 切到 DeepSeek 服务。

LangChain 1.x 推荐使用 `create_agent` 创建工具调用智能体。这个 demo 使用的接口包括：

- `langchain.agents.create_agent`
- `langchain_openai.ChatOpenAI`
- `langchain.tools.tool`

参考：

- DeepSeek API Docs: https://api-docs.deepseek.com/
- LangChain Agents Docs: https://docs.langchain.com/oss/python/langchain/agents
