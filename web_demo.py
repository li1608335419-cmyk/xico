"""xico 智能体服务的 FastAPI 应用入口。"""

from __future__ import annotations

import argparse
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from api.routes.admin import router as admin_router
from api.routes.auth import router as auth_router
from api.routes.chat import router as chat_router
from api.routes.memories import router as memories_router
from api.routes.sessions import router as sessions_router
from storage import init_db


ROOT_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = ROOT_DIR / "frontend"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """服务启动前初始化数据库表结构。"""

    init_db()
    yield


app = FastAPI(title="xico Agent Demo", lifespan=lifespan)


@app.get("/")
def index() -> FileResponse:
    """返回单页前端的入口 HTML。"""

    return FileResponse(FRONTEND_DIR / "index.html")


# API 路由要先挂载，避免 /api/* 请求被后面的静态文件服务接管。
app.include_router(auth_router)
app.include_router(sessions_router)
app.include_router(memories_router)
app.include_router(chat_router)
app.include_router(admin_router)

# 静态文件服务放最后，用来处理前端资源路径。
app.mount("/", StaticFiles(directory=FRONTEND_DIR), name="frontend")


def parse_args() -> argparse.Namespace:
    """解析本地开发服务的启动参数。"""

    parser = argparse.ArgumentParser(description="Serve the xico web demo")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true")
    return parser.parse_args()


def main() -> None:
    """直接运行本文件时启动 uvicorn 服务。"""

    args = parse_args()
    uvicorn.run(
        "web_demo:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )


if __name__ == "__main__":
    main()
