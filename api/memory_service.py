"""从用户文本中提取轻量长期记忆的辅助函数。"""

from __future__ import annotations

import re

from storage import add_memory


def capture_memory_from_user_text(user_id: int, text: str, message_id: int) -> None:
    """把“请记住...”这类简单指令保存为用户长期记忆。"""

    patterns = [
        r"你要记住[:：]?\s*(.+)",
        r"请记住[:：]?\s*(.+)",
        r"记住[:：]?\s*(.+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text.strip())
        if match:
            content = re.split(r"[。！？!?；;\n]", match.group(1).strip(), maxsplit=1)[0].strip()
            if content:
                add_memory(user_id, content, message_id)
            return
