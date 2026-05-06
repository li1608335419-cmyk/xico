"""认证相关接口：注册、登录、登出和当前用户信息。"""

from __future__ import annotations

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from sqlalchemy.exc import IntegrityError

from api.dependencies import COOKIE_NAME, require_user, set_auth_cookie
from api.observability_service import record_audit
from api.schemas import AuthRequest, LoginRequest
from storage import authenticate_user, create_auth_session, create_user, delete_auth_session, get_user_by_token


router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register")
def register(request: AuthRequest, response: Response) -> dict[str, object]:
    """创建用户账号，并在注册成功后自动登录。"""

    try:
        user = create_user(request.email, request.password, request.display_name)
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="该邮箱已注册") from exc

    token = create_auth_session(int(user["id"]))
    set_auth_cookie(response, token)
    record_audit(
        "auth.register",
        user_id=int(user["id"]),
        target_type="user",
        target_id=user["id"],
        metadata={"role": user.get("role")},
    )
    return {"user": user}


@router.post("/login")
def login(request: LoginRequest, response: Response) -> dict[str, object]:
    """校验邮箱和密码，成功后签发登录会话 Cookie。"""

    user = authenticate_user(request.email, request.password)
    if not user:
        raise HTTPException(status_code=401, detail="邮箱或密码错误")

    token = create_auth_session(int(user["id"]))
    set_auth_cookie(response, token)
    record_audit("auth.login", user_id=int(user["id"]), target_type="user", target_id=user["id"])
    return {"user": user}


@router.post("/logout")
def logout(response: Response, xico_session: str | None = Cookie(default=None)) -> dict[str, str]:
    """删除服务端会话 token，并清理浏览器 Cookie。"""

    user = get_user_by_token(xico_session)
    delete_auth_session(xico_session)
    response.delete_cookie(COOKIE_NAME)
    record_audit("auth.logout", user_id=int(user["id"]) if user else None)
    return {"ok": "true"}


@router.get("/me")
def me(user: dict[str, object] = Depends(require_user)) -> dict[str, object]:
    """返回当前已登录用户的信息。"""

    return {"user": user}
