"""pytest 共享 fixture 和辅助函数，供所有测试模块使用。"""

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy import create_engine
from sqlalchemy import event as sa_event
from sqlalchemy.orm import sessionmaker

import storage as st


@pytest.fixture(autouse=True)
def test_database(tmp_path, monkeypatch):
    """每个测试用独立临时 SQLite，避免测试间相互污染。"""
    db_url = f"sqlite:///{tmp_path}/test.db"
    eng = create_engine(
        db_url,
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )

    @sa_event.listens_for(eng, "connect")
    def enable_fk(dbapi_conn, _):
        """SQLite 默认不启用外键约束，这里显式开启。"""
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    sess_factory = sessionmaker(bind=eng, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(st, "engine", eng)
    monkeypatch.setattr(st, "SessionLocal", sess_factory)
    monkeypatch.setattr(st, "DATABASE_URL", db_url)
    st.Base.metadata.create_all(bind=eng)
    yield eng
    st.Base.metadata.drop_all(bind=eng)


@pytest_asyncio.fixture
async def client(test_database):
    """返回 FastAPI 异步测试客户端，已挂载测试数据库。"""
    from web_demo import app
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c


async def register_and_login(client, email: str, password: str, display_name: str):
    """辅助函数：注册并自动登录，返回响应对象。"""
    resp = await client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "display_name": display_name},
    )
    assert resp.status_code == 200
    return resp


@pytest_asyncio.fixture
async def admin_client(client):
    """第一个注册用户自动获得 admin 角色，返回已登录的客户端。"""
    await register_and_login(client, "admin@test.com", "password123", "管理员")
    return client


@pytest_asyncio.fixture
async def user_client(client):
    """第二个注册用户为普通 user 角色，返回已登录的客户端。"""
    # 先注册 admin 占据第一个位置
    await register_and_login(client, "admin@test.com", "password123", "管理员")
    await client.post("/api/auth/logout")
    # 注册并登录普通用户
    await register_and_login(client, "user@test.com", "password123", "普通用户")
    return client
