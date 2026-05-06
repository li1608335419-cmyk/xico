"""管理接口，用于查看业务审计日志。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from api.dependencies import require_admin
from storage import list_audit_logs


router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/audit-logs")
def audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    _user: dict[str, object] = Depends(require_admin),
) -> dict[str, object]:
    """查询最近的审计日志。"""

    return {"audit_logs": list_audit_logs(limit)}
