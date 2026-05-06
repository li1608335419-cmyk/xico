"""审计日志辅助函数；模型和工具链路交给 LangSmith。"""

from __future__ import annotations

import json

from storage import write_audit_log


def safe_json(payload: dict[str, object]) -> str:
    """把审计上下文转换成 JSON 字符串，失败时也不影响主流程。"""

    try:
        return json.dumps(payload, ensure_ascii=False)
    except TypeError:
        return json.dumps({"raw": str(payload)}, ensure_ascii=False)


def record_audit(
    action: str,
    *,
    user_id: int | None = None,
    target_type: str | None = None,
    target_id: str | int | None = None,
    metadata: dict[str, object] | None = None,
) -> None:
    """写审计日志；日志失败不应该打断用户的正常请求。"""

    try:
        write_audit_log(
            action,
            user_id=user_id,
            target_type=target_type,
            target_id=str(target_id) if target_id is not None else None,
            metadata_json=safe_json(metadata or {}),
        )
    except Exception:
        return
