"""对话会话相关的业务辅助函数。"""

from __future__ import annotations

import re

from fastapi import HTTPException

from storage import create_chat_session, get_chat_session, update_session_title


def ensure_session(user_id: int, session_id: int) -> dict[str, object]:
    """只返回属于当前用户的会话，避免越权访问。"""

    session = get_chat_session(user_id, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    return session


def resolve_session(user_id: int, session_id: int | None, question: str) -> dict[str, object]:
    """优先复用已有会话；没有会话 ID 时用首条问题创建新会话。"""

    if session_id:
        return ensure_session(user_id, session_id)
    return create_chat_session(user_id, title=make_title(question))


def make_title(text: str) -> str:
    """从首条用户消息生成适合侧边栏展示的短标题。"""

    title = re.sub(r"\s+", " ", text.strip())
    if len(title) <= 18:
        return title or "新对话"
    return f"{title[:18]}..."


def maybe_update_title(user_id: int, session_id: int, question: str) -> None:
    """首条真实消息发送后，把默认标题替换成更有意义的标题。"""

    session = ensure_session(user_id, session_id)
    if session["title"] == "新对话":
        update_session_title(user_id, session_id, make_title(question))
