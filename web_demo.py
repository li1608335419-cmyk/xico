"""FastAPI web server for the LangChain + DeepSeek agent demo."""

from __future__ import annotations

import argparse
import json
import re
from contextlib import asynccontextmanager
from collections.abc import Iterator
from pathlib import Path

import sqlite3
import uvicorn
from fastapi import Cookie, FastAPI, HTTPException, Response
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field

from agent_demo import ask_agent, ask_agent_event_stream
from storage import (
    add_memory,
    add_message,
    authenticate_user,
    create_auth_session,
    create_chat_session,
    create_user,
    delete_chat_session,
    delete_auth_session,
    get_chat_session,
    get_user_by_token,
    init_db,
    list_chat_sessions,
    list_memories,
    list_messages,
    recent_messages_for_context,
    update_session_title,
)


ROOT_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = ROOT_DIR / "frontend"
COOKIE_NAME = "xico_session"

@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="xico Agent Demo", lifespan=lifespan)


class AuthRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6)
    display_name: str | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1)
    thinking: bool = False
    web_search: bool = False
    model: str | None = None
    session_id: int | None = None


class SessionCreateRequest(BaseModel):
    title: str | None = None


class MemoryCreateRequest(BaseModel):
    content: str = Field(..., min_length=1)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


@app.post("/api/auth/register")
def register(request: AuthRequest, response: Response) -> dict[str, object]:
    try:
        user = create_user(request.email, request.password, request.display_name)
    except sqlite3.IntegrityError as exc:
        raise HTTPException(status_code=409, detail="该邮箱已注册") from exc

    token = create_auth_session(int(user["id"]))
    set_auth_cookie(response, token)
    return {"user": user}


@app.post("/api/auth/login")
def login(request: LoginRequest, response: Response) -> dict[str, object]:
    user = authenticate_user(request.email, request.password)
    if not user:
        raise HTTPException(status_code=401, detail="邮箱或密码错误")

    token = create_auth_session(int(user["id"]))
    set_auth_cookie(response, token)
    return {"user": user}


@app.post("/api/auth/logout")
def logout(response: Response, xico_session: str | None = Cookie(default=None)) -> dict[str, str]:
    delete_auth_session(xico_session)
    response.delete_cookie(COOKIE_NAME)
    return {"ok": "true"}


@app.get("/api/auth/me")
def me(xico_session: str | None = Cookie(default=None)) -> dict[str, object]:
    user = require_user(xico_session)
    return {"user": user}


@app.get("/api/sessions")
def sessions(xico_session: str | None = Cookie(default=None)) -> dict[str, object]:
    user = require_user(xico_session)
    return {"sessions": list_chat_sessions(int(user["id"]))}


@app.post("/api/sessions")
def new_session(
    request: SessionCreateRequest,
    xico_session: str | None = Cookie(default=None),
) -> dict[str, object]:
    user = require_user(xico_session)
    session = create_chat_session(int(user["id"]), request.title or "新对话")
    return {"session": session}


@app.get("/api/sessions/{session_id}/messages")
def session_messages(
    session_id: int,
    xico_session: str | None = Cookie(default=None),
) -> dict[str, object]:
    user = require_user(xico_session)
    ensure_session(int(user["id"]), session_id)
    return {"messages": list_messages(int(user["id"]), session_id)}


@app.delete("/api/sessions/{session_id}")
def remove_session(
    session_id: int,
    xico_session: str | None = Cookie(default=None),
) -> dict[str, bool]:
    user = require_user(xico_session)
    deleted = delete_chat_session(int(user["id"]), session_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="会话不存在")
    return {"ok": True}


@app.get("/api/memories")
def memories(xico_session: str | None = Cookie(default=None)) -> dict[str, object]:
    user = require_user(xico_session)
    return {"memories": list_memories(int(user["id"]))}


@app.post("/api/memories")
def create_memory(
    request: MemoryCreateRequest,
    xico_session: str | None = Cookie(default=None),
) -> dict[str, object]:
    user = require_user(xico_session)
    memory = add_memory(int(user["id"]), request.content)
    return {"memory": memory}


@app.post("/api/chat")
def chat(
    request: ChatRequest,
    xico_session: str | None = Cookie(default=None),
) -> dict[str, object]:
    user = require_user(xico_session)
    session = resolve_session(int(user["id"]), request.session_id, request.question)
    user_message = add_message(int(session["id"]), "user", request.question.strip())
    capture_memory_from_user_text(int(user["id"]), request.question, int(user_message["id"]))

    try:
        answer = ask_agent(
            request.question.strip(),
            thinking=request.thinking,
            model_name=request.model,
            extra_context=build_context(
                int(user["id"]),
                int(session["id"]),
                force_web_search=request.web_search,
            ),
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    add_message(int(session["id"]), "assistant", answer)
    maybe_update_title(int(user["id"]), int(session["id"]), request.question)
    return {"answer": answer, "session": session}


@app.post("/api/chat/stream")
def chat_stream(
    request: ChatRequest,
    xico_session: str | None = Cookie(default=None),
) -> StreamingResponse:
    user = require_user(xico_session)
    session = resolve_session(int(user["id"]), request.session_id, request.question)
    user_message = add_message(int(session["id"]), "user", request.question.strip())
    capture_memory_from_user_text(int(user["id"]), request.question, int(user_message["id"]))

    return StreamingResponse(
        stream_agent_events(request, int(user["id"]), int(session["id"])),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "close",
            "X-Accel-Buffering": "no",
        },
    )


def stream_agent_events(request: ChatRequest, user_id: int, session_id: int) -> Iterator[str]:
    answer_parts: list[str] = []
    try:
        yield format_sse("session", {"id": session_id})
        for event in ask_agent_event_stream(
            request.question.strip(),
            thinking=request.thinking,
            model_name=request.model,
            extra_context=build_context(
                user_id,
                session_id,
                force_web_search=request.web_search,
            ),
        ):
            if event["type"] == "token":
                answer_parts.append(event["content"])
            yield format_sse(event["type"], {"content": event["content"]})

        answer = "".join(answer_parts)
        if answer:
            add_message(session_id, "assistant", answer)
        maybe_update_title(user_id, session_id, request.question)
        yield format_sse("done", {"session_id": session_id})
    except Exception as exc:
        yield format_sse("error", {"error": str(exc)})


def require_user(token: str | None) -> dict[str, object]:
    user = get_user_by_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="请先登录")
    return user


def set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=14 * 24 * 60 * 60,
        httponly=True,
        samesite="lax",
    )


def ensure_session(user_id: int, session_id: int) -> dict[str, object]:
    session = get_chat_session(user_id, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    return session


def resolve_session(user_id: int, session_id: int | None, question: str) -> dict[str, object]:
    if session_id:
        return ensure_session(user_id, session_id)
    return create_chat_session(user_id, title=make_title(question))


def make_title(text: str) -> str:
    title = re.sub(r"\s+", " ", text.strip())
    if len(title) <= 18:
        return title or "新对话"
    return f"{title[:18]}..."


def maybe_update_title(user_id: int, session_id: int, question: str) -> None:
    session = ensure_session(user_id, session_id)
    if session["title"] == "新对话":
        update_session_title(user_id, session_id, make_title(question))


def capture_memory_from_user_text(user_id: int, text: str, message_id: int) -> None:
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


def build_context(user_id: int, session_id: int, force_web_search: bool = False) -> str:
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
    data = json.dumps(payload, ensure_ascii=False)
    return f"event: {event}\ndata: {data}\n\n"


app.mount("/", StaticFiles(directory=FRONTEND_DIR), name="frontend")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Serve the xico web demo")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    uvicorn.run(
        "web_demo:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )


if __name__ == "__main__":
    main()
