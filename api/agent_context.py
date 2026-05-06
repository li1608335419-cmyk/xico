"""Agent 对话的上下文拼装和 SSE 格式化工具。"""

from __future__ import annotations

import json

from storage import list_memories, recent_messages_for_context


def build_context(user_id: int, session_id: int, force_web_search: bool = False) -> str:
    """拼装本次请求注入给 Agent 的私有上下文。"""

    memories = list_memories(user_id)
    recent_messages = recent_messages_for_context(user_id, session_id, limit=8)
    sections: list[str] = []

    if memories:
        memory_lines = "\n".join(f"- {memory['content']}" for memory in memories[:12])
        sections.append(f"长期记忆:\n{memory_lines}")

    if recent_messages:
        history_lines = "\n".join(
            f"{message['role']}: {message['content']}" for message in recent_messages
        )
        sections.append(f"最近会话:\n{history_lines}")

    if force_web_search:
        sections.append("本轮用户已开启网页搜索按钮。请优先调用 web_search 工具查询互联网信息，并在回答中给出来源链接。")

    return "\n\n".join(sections)


def format_sse(event: str, payload: dict[str, object]) -> str:
    """把一个事件序列化成 Server-Sent Events 文本格式。"""

    data = json.dumps(payload, ensure_ascii=False)
    return f"event: {event}\ndata: {data}\n\n"
