"""A small LangChain agent demo powered by DeepSeek's OpenAI-compatible API."""

from __future__ import annotations

import argparse
import math
import os
from datetime import datetime
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.tools import tool
from langchain_openai import ChatOpenAI


DEFAULT_SYSTEM_PROMPT = """你是一个简洁、可靠的中文智能体。
你可以使用工具完成计算和获取当前时间。
当需要精确计算时必须调用 calculator 工具，不要心算。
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


def build_agent():
    """Build a LangChain agent that talks to DeepSeek through ChatOpenAI."""
    load_dotenv()

    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        raise RuntimeError(
            "缺少 DEEPSEEK_API_KEY。请复制 .env.example 为 .env，并填入你的 DeepSeek API Key。"
        )

    model = ChatOpenAI(
        api_key=api_key,
        base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        model=os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash"),
        temperature=0.2,
        # DeepSeek V4 defaults to thinking mode. Generic LangChain tool agents
        # do not preserve DeepSeek's reasoning_content field between tool calls,
        # so keep this demo in non-thinking mode for OpenAI-compatible agents.
        extra_body={"thinking": {"type": "disabled"}},
    )

    return create_agent(
        model=model,
        tools=[calculator, current_time],
        system_prompt=DEFAULT_SYSTEM_PROMPT,
    )


def ask_agent(question: str) -> str:
    agent = build_agent()
    result = agent.invoke({"messages": [{"role": "user", "content": question}]})
    final_message = result["messages"][-1]
    return final_message.content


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
