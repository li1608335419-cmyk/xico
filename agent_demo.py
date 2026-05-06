"""基于 DeepSeek OpenAI 兼容接口的 LangChain 智能体示例。"""

from __future__ import annotations

import argparse
import json
import math
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.tools import tool
from langchain_core.messages import AIMessageChunk
from langchain_openai import ChatOpenAI
from langsmith import traceable
from langsmith.wrappers import wrap_openai
from openai import OpenAI


DEFAULT_SYSTEM_PROMPT = """你是一个简洁、可靠的中文智能体。
你可以使用工具完成计算和获取当前时间。
当需要精确计算时必须调用 calculator 工具，不要心算。
当用户询问最新信息、新闻、官网、价格、政策、版本、文档、网页内容，或明确要求查询网站时，优先调用 web_search 工具。
使用 web_search 的结果回答时，请给出关键来源链接。
回答时说明关键步骤，但不要输出工具调用的内部 JSON。"""


@tool
def calculator(expression: str) -> str:
    """计算一个数学表达式。支持常见运算符和 math 模块函数，例如 sqrt(16)、sin(pi/2)。"""
    allowed_names = {
        name: value
        for name, value in math.__dict__.items()
        if not name.startswith("__")
    }
    allowed_names.update({"abs": abs, "round": round, "min": min, "max": max})

    try:
        result = eval(expression, {"__builtins__": {}}, allowed_names)
    except Exception as exc:
        return f"计算失败: {exc}"

    return str(result)


@tool
def current_time(timezone: str = "Asia/Shanghai") -> str:
    """获取指定时区的当前时间。时区示例: Asia/Shanghai, UTC, America/New_York。"""
    try:
        now = datetime.now(ZoneInfo(timezone))
    except Exception as exc:
        return f"无法识别时区 {timezone!r}: {exc}"

    return now.strftime("%Y-%m-%d %H:%M:%S %Z")


@tool
def web_search(query: str, max_results: int = 5) -> str:
    """使用 Tavily 搜索互联网，适合查询最新信息、官网资料、新闻、价格、文档和公开网页内容。"""
    load_dotenv()
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        return "搜索失败: 缺少 TAVILY_API_KEY，请在 .env 中配置。"

    safe_max_results = max(1, min(int(max_results or 5), 8))
    try:
        response = httpx.post(
            "https://api.tavily.com/search",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "query": query,
                "search_depth": "basic",
                "max_results": safe_max_results,
                "include_answer": "basic",
                "include_raw_content": False,
                "include_images": False,
            },
            timeout=12,
        )
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        return f"搜索失败: {exc}"

    lines = [f"查询: {payload.get('query', query)}"]
    if payload.get("answer"):
        lines.append(f"摘要: {payload['answer']}")

    results = payload.get("results") or []
    for index, result in enumerate(results, start=1):
        title = result.get("title") or "Untitled"
        url = result.get("url") or ""
        content = (result.get("content") or "").strip()
        lines.append(f"{index}. {title}\nURL: {url}\n内容: {content}")

    if not results:
        lines.append("未找到相关搜索结果。")

    return "\n\n".join(lines)


DEEPSEEK_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "calculator",
            "description": calculator.description,
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "要计算的数学表达式，例如 sqrt(16) 或 sin(pi/2)。",
                    }
                },
                "required": ["expression"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "current_time",
            "description": current_time.description,
            "parameters": {
                "type": "object",
                "properties": {
                    "timezone": {
                        "type": "string",
                        "description": "IANA 时区名称，例如 Asia/Shanghai, UTC, America/New_York。",
                    }
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": web_search.description,
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "要搜索的自然语言查询。",
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "返回结果数量，建议 3 到 5。",
                    },
                },
                "required": ["query"],
            },
        },
    },
]

TOOL_MAP = {
    "calculator": calculator,
    "current_time": current_time,
    "web_search": web_search,
}

ALLOWED_MODELS = {
    "deepseek-v4-flash",
    "deepseek-v4-pro",
}


def deepseek_thinking_enabled() -> bool:
    """读取环境变量，判断默认是否启用 DeepSeek 思考模式。"""

    value = os.getenv("DEEPSEEK_THINKING", "enabled").strip().lower()
    return value in {"1", "true", "yes", "on", "enabled"}


def resolve_model(model_name: str | None = None) -> str:
    """解析并校验本次请求使用的模型名称。"""

    model = (model_name or os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash")).strip()
    if model not in ALLOWED_MODELS:
        allowed = ", ".join(sorted(ALLOWED_MODELS))
        raise ValueError(f"不支持的模型: {model}。可选模型: {allowed}")
    return model


def build_system_prompt(extra_context: str | None = None) -> str:
    """把基础系统提示词和用户上下文合并成最终系统提示词。"""

    if not extra_context:
        return DEFAULT_SYSTEM_PROMPT
    return f"{DEFAULT_SYSTEM_PROMPT}\n\n以下是当前用户的长期记忆和会话上下文，请在相关时自然使用：\n{extra_context}"


def build_agent(model_name: str | None = None, extra_context: str | None = None):
    """构建通过 ChatOpenAI 调用 DeepSeek 的 LangChain Agent。"""
    load_dotenv()

    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        raise RuntimeError(
            "缺少 DEEPSEEK_API_KEY。请复制 .env.example 为 .env，并填入你的 DeepSeek API Key。"
        )

    model = ChatOpenAI(
        api_key=api_key,
        base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        model=resolve_model(model_name),
        temperature=0.2,
        # DeepSeek V4 默认可能开启 thinking mode。
        # 通用 LangChain 工具 Agent 不会在工具调用之间保留 reasoning_content，
        # 所以普通 LangChain 路径里显式关闭思考，思考模式走下方原生循环。
        extra_body={"thinking": {"type": "disabled"}},
    )

    return create_agent(
        model=model,
        tools=[calculator, current_time, web_search],
        system_prompt=build_system_prompt(extra_context),
    )


def build_deepseek_client(model_name: str | None = None) -> tuple[OpenAI, str]:
    load_dotenv()

    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        raise RuntimeError(
            "缺少 DEEPSEEK_API_KEY。请复制 .env.example 为 .env，并填入你的 DeepSeek API Key。"
        )

    client = wrap_openai(OpenAI(
        api_key=api_key,
        base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
    ))
    return client, resolve_model(model_name)


@traceable(name="deepseek_tool_call", run_type="tool")
def record_tool_trace(name: str, arguments: str, result: str, status: str) -> str:
    """把 DeepSeek 原生工具调用结果交给 LangSmith 记录。"""

    return result


def call_tool_with_observation(name: str, arguments: str) -> dict[str, object]:
    """执行工具并返回流式前端需要的结构化结果。"""

    tool_to_call = TOOL_MAP.get(name)
    if tool_to_call is None:
        return {
            "result": f"未知工具: {name}",
            "status": "error",
        }

    try:
        payload = json.loads(arguments or "{}")
    except json.JSONDecodeError as exc:
        return {
            "result": f"工具参数 JSON 解析失败: {exc}",
            "status": "error",
        }

    try:
        result = str(tool_to_call.invoke(payload))
        status = "error" if result.startswith(("搜索失败:", "计算失败:", "无法识别时区")) else "ok"
        return {
            "result": result,
            "status": status,
        }
    except Exception as exc:
        return {
            "result": f"工具执行失败: {exc}",
            "status": "error",
        }


def call_tool(name: str, arguments: str) -> str:
    """执行工具并只返回文本结果，兼容旧的调用路径。"""

    return str(call_tool_with_observation(name, arguments)["result"])


def ask_deepseek_thinking_agent(
    question: str,
    model_name: str | None = None,
    extra_context: str | None = None,
) -> str:
    answer = []
    for event in ask_deepseek_thinking_events(
        question,
        model_name=model_name,
        extra_context=extra_context,
    ):
        if event["type"] == "token":
            answer.append(event["content"])
    return "".join(answer)


@traceable(name="deepseek_thinking_agent", run_type="chain")
def ask_deepseek_thinking_events(
    question: str,
    model_name: str | None = None,
    extra_context: str | None = None,
):
    client, model = build_deepseek_client(model_name)
    messages: list[dict[str, object]] = [
        {"role": "system", "content": build_system_prompt(extra_context)},
        {"role": "user", "content": question},
    ]

    for _ in range(8):
        stream = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=DEEPSEEK_TOOLS,
            reasoning_effort="high",
            extra_body={"thinking": {"type": "enabled"}},
            stream=True,
        )

        content_parts: list[str] = []
        reasoning_parts: list[str] = []
        tool_calls_by_index: dict[int, dict[str, object]] = {}
        finish_reason = None

        for chunk in stream:
            if not chunk.choices:
                continue

            choice = chunk.choices[0]
            delta = choice.delta
            finish_reason = choice.finish_reason or finish_reason

            reasoning_delta = getattr(delta, "reasoning_content", None)
            if reasoning_delta:
                reasoning_parts.append(reasoning_delta)
                yield {"type": "reasoning", "content": reasoning_delta}

            if delta.content:
                content_parts.append(delta.content)
                yield {"type": "token", "content": delta.content}

            if delta.tool_calls:
                for tool_call_delta in delta.tool_calls:
                    index = tool_call_delta.index
                    tool_call = tool_calls_by_index.setdefault(
                        index,
                        {
                            "id": "",
                            "type": "function",
                            "function": {"name": "", "arguments": ""},
                        },
                    )
                    if tool_call_delta.id:
                        tool_call["id"] = tool_call_delta.id
                    if tool_call_delta.type:
                        tool_call["type"] = tool_call_delta.type

                    function = tool_call["function"]
                    if tool_call_delta.function:
                        if tool_call_delta.function.name:
                            function["name"] = tool_call_delta.function.name
                        if tool_call_delta.function.arguments:
                            function["arguments"] += tool_call_delta.function.arguments

        tool_calls = [tool_calls_by_index[index] for index in sorted(tool_calls_by_index)]
        assistant_message: dict[str, object] = {
            "role": "assistant",
            "content": "".join(content_parts),
        }
        reasoning_content = "".join(reasoning_parts)
        if reasoning_content:
            assistant_message["reasoning_content"] = reasoning_content
        if tool_calls:
            assistant_message["tool_calls"] = tool_calls

        messages.append(assistant_message)

        if finish_reason != "tool_calls" or not tool_calls:
            return

        for tool_call in tool_calls:
            function = tool_call["function"]
            tool_name = str(function["name"])
            tool_arguments = str(function["arguments"])
            tool_observation = call_tool_with_observation(tool_name, tool_arguments)
            tool_result = str(tool_observation["result"])
            record_tool_trace(tool_name, tool_arguments, tool_result, str(tool_observation["status"]))
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call["id"],
                    "content": tool_result,
                }
            )
            yield {
                "type": "tool",
                "content": f"{tool_name} -> {tool_result}",
                "tool_name": tool_name,
                "tool_arguments": tool_arguments,
                "tool_result": tool_result,
                "status": tool_observation["status"],
            }

    yield {"type": "token", "content": "工具调用轮次过多，已停止。"}


def ask_agent(
    question: str,
    thinking: bool | None = None,
    model_name: str | None = None,
    extra_context: str | None = None,
) -> str:
    load_dotenv()
    if deepseek_thinking_enabled() if thinking is None else thinking:
        return ask_deepseek_thinking_agent(
            question,
            model_name=model_name,
            extra_context=extra_context,
        )

    agent = build_agent(model_name, extra_context=extra_context)
    result = agent.invoke({"messages": [{"role": "user", "content": question}]})
    final_message = result["messages"][-1]
    return final_message.content


def ask_agent_stream(
    question: str,
    thinking: bool | None = None,
    model_name: str | None = None,
    extra_context: str | None = None,
):
    """按文本片段流式返回 Agent 的最终回答。"""
    for event in ask_agent_event_stream(
        question,
        thinking=thinking,
        model_name=model_name,
        extra_context=extra_context,
    ):
        if event["type"] == "token":
            yield event["content"]


def ask_agent_event_stream(
    question: str,
    thinking: bool | None = None,
    model_name: str | None = None,
    extra_context: str | None = None,
):
    """为前端页面流式返回思考过程、工具调用和最终回答事件。"""
    load_dotenv()
    if deepseek_thinking_enabled() if thinking is None else thinking:
        yield from ask_deepseek_thinking_events(
            question,
            model_name=model_name,
            extra_context=extra_context,
        )
        return

    agent = build_agent(model_name, extra_context=extra_context)
    stream = agent.stream(
        {"messages": [{"role": "user", "content": question}]},
        stream_mode="messages",
    )

    for message, metadata in stream:
        if metadata.get("langgraph_node") != "model":
            continue
        if not isinstance(message, AIMessageChunk):
            continue
        if message.tool_call_chunks:
            continue
        if isinstance(message.content, str) and message.content:
            yield {"type": "token", "content": message.content}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="LangChain + DeepSeek 智能体 demo")
    parser.add_argument(
        "question",
        nargs="?",
        default="现在北京时间几点？顺便帮我算一下 sqrt(144) + 18 * 3。",
        help="要问智能体的问题",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    answer = ask_agent(args.question)
    print(answer)


if __name__ == "__main__":
    main()
