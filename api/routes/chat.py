"""Agent 对话接口，包括普通响应和 SSE 流式响应。"""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from agent_demo import ask_agent, ask_agent_event_stream
from api.agent_context import build_context, format_sse
from api.dependencies import require_user
from api.memory_service import capture_memory_from_user_text
from api.observability_service import record_audit
from api.schemas import ChatRequest
from api.session_service import maybe_update_title, resolve_session
from storage import add_message


router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("")
def chat(
    request: ChatRequest,
    user: dict[str, object] = Depends(require_user),
) -> dict[str, object]:
    """执行一次普通 Agent 调用，并持久化用户消息和助手回复。"""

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

    record_audit(
        "chat.complete",
        user_id=int(user["id"]),
        target_type="chat_session",
        target_id=session["id"],
        metadata={"thinking": request.thinking, "web_search": request.web_search, "model": request.model},
    )
    add_message(int(session["id"]), "assistant", answer)
    maybe_update_title(int(user["id"]), int(session["id"]), request.question)
    return {"answer": answer, "session": session}


@router.post("/stream")
def chat_stream(
    request: ChatRequest,
    user: dict[str, object] = Depends(require_user),
) -> StreamingResponse:
    """通过 Server-Sent Events 把 Agent 事件流式推送给浏览器。"""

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
    """生成 SSE 消息，同时收集最终助手回复用于入库。"""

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
        record_audit(
            "chat.stream.complete",
            user_id=user_id,
            target_type="chat_session",
            target_id=session_id,
            metadata={"thinking": request.thinking, "web_search": request.web_search, "model": request.model},
        )
        maybe_update_title(user_id, session_id, request.question)
        yield format_sse("done", {"session_id": session_id})
    except Exception as exc:
        yield format_sse("error", {"error": str(exc)})
