"""可复用的 FastAPI 依赖和登录 Cookie 工具。"""

from __future__ import annotations

from fastapi import Cookie, Depends, HTTPException, Response

from storage import get_user_by_token


COOKIE_NAME = "xico_session"


def require_user(xico_session: str | None = Cookie(default=None)) -> dict[str, object]:
    """从 HttpOnly 会话 Cookie 中解析当前登录用户。"""

    user = get_user_by_token(xico_session)
    if not user:
        raise HTTPException(status_code=401, detail="请先登录")
    return user


def require_admin(user: dict[str, object] = Depends(require_user)) -> dict[str, object]:
    """要求当前用户拥有管理员角色。"""

    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user


def set_auth_cookie(response: Response, token: str) -> None:
    """把有效期两周的 HttpOnly 登录 Cookie 写入响应。"""

    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=14 * 24 * 60 * 60,
        httponly=True,
        samesite="lax",
    )
