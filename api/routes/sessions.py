"""对话会话相关接口。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from api.dependencies import require_user
from api.observability_service import record_audit
from api.schemas import SessionCreateRequest
from api.session_service import ensure_session
from storage import create_chat_session, delete_chat_session, list_chat_sessions, list_messages


router = APIRouter(prefix="/api/sessions", tags=["sessions"])


@router.get("")
def sessions(user: dict[str, object] = Depends(require_user)) -> dict[str, object]:
    """列出当前用户的所有对话会话。"""

    return {"sessions": list_chat_sessions(int(user["id"]))}


@router.post("")
def new_session(
    request: SessionCreateRequest,
    user: dict[str, object] = Depends(require_user),
) -> dict[str, object]:
    """为当前用户创建一个空对话会话。"""

    session = create_chat_session(int(user["id"]), request.title or "新对话")
    record_audit(
        "session.create",
        user_id=int(user["id"]),
        target_type="chat_session",
        target_id=session["id"],
        metadata={"title": session["title"]},
    )
    return {"session": session}


@router.get("/{session_id}/messages")
def session_messages(
    session_id: int,
    user: dict[str, object] = Depends(require_user),
) -> dict[str, object]:
    """返回当前用户某个会话里的全部消息。"""

    ensure_session(int(user["id"]), session_id)
    return {"messages": list_messages(int(user["id"]), session_id)}


@router.delete("/{session_id}")
def remove_session(
    session_id: int,
    user: dict[str, object] = Depends(require_user),
) -> dict[str, bool]:
    """删除当前用户拥有的某个对话会话。"""

    deleted = delete_chat_session(int(user["id"]), session_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="会话不存在")
    record_audit(
        "session.delete",
        user_id=int(user["id"]),
        target_type="chat_session",
        target_id=session_id,
    )
    return {"ok": True}
