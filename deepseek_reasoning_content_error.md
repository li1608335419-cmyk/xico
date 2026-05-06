# DeepSeek reasoning_content 400 错误总结

## 错误现象

运行 LangChain + DeepSeek 智能体 demo 时，在模型完成工具调用后的下一轮请求里出现 400 错误：

```text
openai.BadRequestError: Error code: 400 - {
  'error': {
    'message': 'The `reasoning_content` in the thinking mode must be passed back to the API.',
    'type': 'invalid_request_error',
    'param': None,
    'code': 'invalid_request_error'
  }
}
```

报错发生在 LangChain agent 的 `model` 节点中，本质上是 DeepSeek API 拒绝了工具调用后的后续请求。

## 根本原因

DeepSeek V4 系列模型当前默认开启 thinking mode。

在 thinking mode 下，如果模型执行了 tool calls，DeepSeek 会返回一个额外字段：

```text
reasoning_content
```

DeepSeek 要求：同一个工具调用流程中的后续请求，必须把上一轮 assistant message 里的 `reasoning_content` 原样传回 API。

但 LangChain 的通用 `create_agent` + `ChatOpenAI` 工具调用流程主要按 OpenAI 兼容格式处理消息，不会为 DeepSeek 特殊保留并回传 `reasoning_content` 字段。因此流程变成：

1. 用户向 agent 提问。
2. DeepSeek 默认用 thinking mode 响应，并触发工具调用。
3. LangChain 执行本地工具。
4. LangChain 把工具结果发回模型。
5. 这次请求缺少 DeepSeek 要求的 `reasoning_content`。
6. DeepSeek 返回 400。

## 修复方式

最初的修复方式是关闭 DeepSeek thinking mode，让它以普通 OpenAI 兼容工具调用模式运行。

在 `ChatOpenAI` 初始化时加入：

```python
extra_body={"thinking": {"type": "disabled"}}
```

修复后的关键配置：

```python
model = ChatOpenAI(
    api_key=api_key,
    base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
    model=os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash"),
    temperature=0.2,
    extra_body={"thinking": {"type": "disabled"}},
)
```

当前 xico 已经保留了两条调用路径：

- 普通 LangChain `create_agent` 路径：显式关闭 DeepSeek thinking，避免通用 LangChain 工具调用流程丢失 `reasoning_content`。
- DeepSeek thinking 路径：使用原生 OpenAI-compatible 循环，手动保存并回传 `reasoning_content`，同时把 reasoning、tool 和 token 事件通过 SSE 发给前端。

因此现在可以通过 `.env` 控制默认模式：

```bash
DEEPSEEK_THINKING=enabled
```

启用时走原生 DeepSeek thinking loop；设置为 `disabled` 时走 LangChain 通用 agent 路径。

## 验证结果

修复后执行：

```bash
.venv/bin/python agent_demo.py "计算 sqrt(144) + 1，只给结果"
```

返回：

```text
13
```

说明工具调用链路已正常工作，不再触发 `reasoning_content` 相关的 400 错误。

## 经验结论

使用 DeepSeek V4 + LangChain 通用 agent 时，如果只是做普通工具调用 demo，建议显式关闭 thinking mode：

```python
extra_body={"thinking": {"type": "disabled"}}
```

如果确实需要 thinking mode + tool calls，则需要自己管理 OpenAI messages，并在工具调用过程中完整保留和回传 DeepSeek 返回的 `reasoning_content` 字段。当前 xico 的 thinking 模式就是按这个方式实现的。
