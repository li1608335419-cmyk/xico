"""用户长期记忆相关接口。"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from api.dependencies import require_user
from api.observability_service import record_audit
from api.schemas import MemoryCreateRequest
from storage import add_memory, list_memories


router = APIRouter(prefix="/api/memories", tags=["memories"])


@router.get("")
def memories(user: dict[str, object] = Depends(require_user)) -> dict[str, object]:
    """列出当前用户的长期记忆。"""

    return {"memories": list_memories(int(user["id"]))}


@router.post("")
def create_memory(
    request: MemoryCreateRequest,
    user: dict[str, object] = Depends(require_user),
) -> dict[str, object]:
    """为当前用户手动新增一条长期记忆。"""

    memory = add_memory(int(user["id"]), request.content)
    record_audit(
        "memory.create",
        user_id=int(user["id"]),
        target_type="memory",
        target_id=memory["id"],
    )
    return {"memory": memory}
