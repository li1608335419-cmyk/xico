"""FastAPI 路由共享的请求参数模型。"""

from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field


class AuthRequest(BaseModel):
    """用户注册请求体。"""

    email: EmailStr
    password: str = Field(..., min_length=6)
    display_name: str | None = None


class LoginRequest(BaseModel):
    """用户登录请求体。"""

    email: EmailStr
    password: str = Field(..., min_length=1)


class ChatRequest(BaseModel):
    """普通对话和流式对话共用的请求体。"""

    question: str = Field(..., min_length=1)
    thinking: bool = False
    web_search: bool = False
    model: str | None = None
    session_id: int | None = None


class SessionCreateRequest(BaseModel):
    """创建新会话的请求体。"""

    title: str | None = None


class MemoryCreateRequest(BaseModel):
    """手动新增用户长期记忆的请求体。"""

    content: str = Field(..., min_length=1)
