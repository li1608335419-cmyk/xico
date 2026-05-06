"""用户、会话、消息、记忆和观测数据的数据库访问层。"""

from __future__ import annotations

import hashlib
import os
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    create_engine,
    event,
    inspect,
    text,
)
from dotenv import load_dotenv
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker


ROOT_DIR = Path(__file__).resolve().parent
load_dotenv(ROOT_DIR / ".env")
DEFAULT_DATABASE_URL = f"sqlite:///{ROOT_DIR / 'xico.db'}"
DATABASE_URL = os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)
DEFAULT_USER_ROLE = "user"
ADMIN_USER_ROLE = "admin"


def utc_now() -> datetime:
    """返回带 UTC 时区的当前时间，统一用于所有数据库时间字段。"""

    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """SQLAlchemy ORM 模型的声明式基类。"""

    pass


class TimestampMixin:
    """给所有业务表统一增加创建时间和更新时间。"""

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


class User(TimestampMixin, Base):
    """用户账号表，保存登录身份、公开展示名称和权限角色。"""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default=DEFAULT_USER_ROLE, index=True)

    auth_sessions: Mapped[list[AuthSession]] = relationship(back_populates="user", cascade="all, delete-orphan")
    chat_sessions: Mapped[list[ChatSession]] = relationship(back_populates="user", cascade="all, delete-orphan")
    memories: Mapped[list[Memory]] = relationship(back_populates="user", cascade="all, delete-orphan")


class AuthSession(TimestampMixin, Base):
    """登录会话表，用服务端 token 支撑 HttpOnly Cookie 登录态。"""

    __tablename__ = "auth_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)

    user: Mapped[User] = relationship(back_populates="auth_sessions")


class ChatSession(TimestampMixin, Base):
    """对话会话表，对应左侧列表中的一条会话。"""

    __tablename__ = "chat_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False, default="新对话")

    user: Mapped[User] = relationship(back_populates="chat_sessions")
    messages: Mapped[list[ChatMessage]] = relationship(back_populates="session", cascade="all, delete-orphan")

    __table_args__ = (Index("ix_chat_sessions_user_updated", "user_id", "updated_at"),)


class ChatMessage(TimestampMixin, Base):
    """对话消息表，保存用户消息和助手回复。"""

    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)

    session: Mapped[ChatSession] = relationship(back_populates="messages")

    __table_args__ = (
        Index("ix_chat_messages_session_id_id", "session_id", "id"),
    )


class Memory(TimestampMixin, Base):
    """用户长期记忆表，用于后续对话的个性化上下文。"""

    __tablename__ = "memories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    source_message_id: Mapped[int | None] = mapped_column(
        ForeignKey("chat_messages.id", ondelete="SET NULL"),
        nullable=True,
    )

    user: Mapped[User] = relationship(back_populates="memories")

    __table_args__ = (Index("ix_memories_user_updated", "user_id", "updated_at"),)


class ToolCall(TimestampMixin, Base):
    """工具调用日志表，后续用于排查工具行为和统计调用量。"""

    __tablename__ = "tool_calls"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    session_id: Mapped[int | None] = mapped_column(
        ForeignKey("chat_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    tool_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    input_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    output_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ok")
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)


class ModelCall(TimestampMixin, Base):
    """模型调用日志表，后续用于记录模型、耗时和 token 用量。"""

    __tablename__ = "model_calls"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    session_id: Mapped[int | None] = mapped_column(
        ForeignKey("chat_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    model_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ok")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class AuditLog(TimestampMixin, Base):
    """审计日志表，后续用于记录关键用户操作和管理动作。"""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    target_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    target_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    metadata_json: Mapped[str | None] = mapped_column(Text, nullable=True)


engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
    pool_pre_ping=True,
)

if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
        """SQLite 默认不启用外键约束，这里显式打开级联删除能力。"""

        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@contextmanager
def db_session() -> Iterator[Session]:
    """提供统一的数据库会话上下文，自动提交或回滚事务。"""

    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db() -> None:
    """初始化数据库表，并兼容旧版本地 SQLite 文件。"""

    Base.metadata.create_all(bind=engine)
    if DATABASE_URL.startswith("sqlite"):
        apply_sqlite_compatibility_migrations()


def apply_sqlite_compatibility_migrations() -> None:
    """旧 demo 的 SQLite 文件缺少部分字段时，补齐 ORM 版本需要的列。"""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    desired_columns = {
        "users": {"updated_at": "DATETIME", "role": f"VARCHAR(32) DEFAULT '{DEFAULT_USER_ROLE}'"},
        "auth_sessions": {"updated_at": "DATETIME"},
        "chat_messages": {"updated_at": "DATETIME"},
    }
    with engine.begin() as conn:
        for table_name, columns in desired_columns.items():
            if table_name not in existing_tables:
                continue
            existing_columns = {column["name"] for column in inspector.get_columns(table_name)}
            for column_name, column_type in columns.items():
                if column_name not in existing_columns:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}"))
                    if column_name == "role":
                        conn.execute(text(f"UPDATE {table_name} SET {column_name} = '{DEFAULT_USER_ROLE}' WHERE {column_name} IS NULL"))
                    else:
                        conn.execute(text(f"UPDATE {table_name} SET {column_name} = created_at WHERE {column_name} IS NULL"))

        if "users" in existing_tables:
            admin_count = conn.execute(text("SELECT COUNT(*) FROM users WHERE role = 'admin'")).scalar_one()
            if admin_count == 0:
                first_user_id = conn.execute(text("SELECT id FROM users ORDER BY id ASC LIMIT 1")).scalar()
                if first_user_id is not None:
                    conn.execute(text("UPDATE users SET role = 'admin' WHERE id = :user_id"), {"user_id": first_user_id})


def hash_password(password: str) -> str:
    """使用 PBKDF2 给密码加盐哈希，避免明文密码入库。"""

    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 210_000)
    return f"pbkdf2_sha256$210000${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """校验用户输入密码是否匹配数据库中的哈希值。"""

    try:
        algorithm, iterations, salt_hex, digest_hex = stored_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iterations),
        )
        return secrets.compare_digest(digest.hex(), digest_hex)
    except Exception:
        return False


def serialize_datetime(value: Any) -> Any:
    """把 datetime 转成 ISO 字符串，方便 FastAPI JSON 序列化。"""

    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    return value


def model_to_dict(model: Any, fields: list[str]) -> dict[str, object]:
    """按字段白名单把 ORM 对象转换成普通字典。"""

    return {field: serialize_datetime(getattr(model, field)) for field in fields}


def user_public_dict(user: User) -> dict[str, object]:
    """返回用户公开信息，避免把 password_hash 暴露给接口。"""

    return model_to_dict(user, ["id", "email", "display_name", "role", "created_at", "updated_at"])


def session_dict(chat_session: ChatSession) -> dict[str, object]:
    """把会话 ORM 对象转换成接口返回字典。"""

    return model_to_dict(chat_session, ["id", "user_id", "title", "created_at", "updated_at"])


def message_dict(message: ChatMessage) -> dict[str, object]:
    """把消息 ORM 对象转换成接口返回字典。"""

    return model_to_dict(message, ["id", "session_id", "role", "content", "created_at", "updated_at"])


def memory_dict(memory: Memory) -> dict[str, object]:
    """把记忆 ORM 对象转换成接口返回字典。"""

    return model_to_dict(memory, ["id", "user_id", "content", "source_message_id", "created_at", "updated_at"])


def create_user(email: str, password: str, display_name: str | None = None) -> dict[str, object]:
    """创建新用户，并返回不含密码哈希的公开用户信息。"""

    clean_email = email.strip().lower()
    name = (display_name or clean_email.split("@", 1)[0] or "xico 用户").strip()
    with db_session() as session:
        role = ADMIN_USER_ROLE if session.query(User).count() == 0 else DEFAULT_USER_ROLE
        user = User(email=clean_email, display_name=name, password_hash=hash_password(password), role=role)
        session.add(user)
        session.flush()
        return user_public_dict(user)


def authenticate_user(email: str, password: str) -> dict[str, object] | None:
    """根据邮箱和密码认证用户，失败时返回 None。"""

    with db_session() as session:
        user = session.query(User).filter(User.email == email.strip().lower()).one_or_none()
        if not user or not verify_password(password, user.password_hash):
            return None
        return user_public_dict(user)


def create_auth_session(user_id: int) -> str:
    """为用户创建服务端登录会话，并返回浏览器 Cookie 使用的 token。"""

    token = secrets.token_urlsafe(32)
    expires_at = utc_now() + timedelta(days=14)
    with db_session() as session:
        session.add(AuthSession(user_id=user_id, token=token, expires_at=expires_at))
    return token


def get_user_by_token(token: str | None) -> dict[str, object] | None:
    """根据登录 token 查询有效用户；token 缺失或过期时返回 None。"""

    if not token:
        return None
    with db_session() as session:
        auth_session = (
            session.query(AuthSession)
            .join(User)
            .filter(AuthSession.token == token, AuthSession.expires_at > utc_now())
            .one_or_none()
        )
        if not auth_session:
            return None
        return user_public_dict(auth_session.user)


def delete_auth_session(token: str | None) -> None:
    """删除一个登录会话 token，常用于用户登出。"""

    if not token:
        return
    with db_session() as session:
        session.query(AuthSession).filter(AuthSession.token == token).delete()


def create_chat_session(user_id: int, title: str = "新对话") -> dict[str, object]:
    """为指定用户创建一条新的对话会话。"""

    with db_session() as session:
        chat_session = ChatSession(user_id=user_id, title=title)
        session.add(chat_session)
        session.flush()
        return session_dict(chat_session)


def list_chat_sessions(user_id: int) -> list[dict[str, object]]:
    """按更新时间倒序列出用户的会话。"""

    with db_session() as session:
        rows = (
            session.query(ChatSession)
            .filter(ChatSession.user_id == user_id)
            .order_by(ChatSession.updated_at.desc())
            .all()
        )
        return [session_dict(row) for row in rows]


def get_chat_session(user_id: int, session_id: int) -> dict[str, object] | None:
    """查询用户拥有的某个会话，不存在或不属于该用户时返回 None。"""

    with db_session() as session:
        row = (
            session.query(ChatSession)
            .filter(ChatSession.id == session_id, ChatSession.user_id == user_id)
            .one_or_none()
        )
        return session_dict(row) if row else None


def delete_chat_session(user_id: int, session_id: int) -> bool:
    """删除用户拥有的某个会话，返回是否真的删除了数据。"""

    with db_session() as session:
        deleted = (
            session.query(ChatSession)
            .filter(ChatSession.id == session_id, ChatSession.user_id == user_id)
            .delete()
        )
        return deleted > 0


def add_message(session_id: int, role: str, content: str) -> dict[str, object]:
    """向会话写入一条消息，并同步刷新会话更新时间。"""

    now = utc_now()
    with db_session() as session:
        message = ChatMessage(session_id=session_id, role=role, content=content, created_at=now, updated_at=now)
        session.add(message)
        chat_session = session.get(ChatSession, session_id)
        if chat_session:
            chat_session.updated_at = now
        session.flush()
        return message_dict(message)


def list_messages(user_id: int, session_id: int) -> list[dict[str, object]]:
    """列出用户某个会话中的全部消息，并校验会话归属。"""

    with db_session() as session:
        rows = (
            session.query(ChatMessage)
            .join(ChatSession)
            .filter(ChatSession.id == session_id, ChatSession.user_id == user_id)
            .order_by(ChatMessage.id.asc())
            .all()
        )
        return [message_dict(row) for row in rows]


def recent_messages_for_context(user_id: int, session_id: int, limit: int = 8) -> list[dict[str, object]]:
    """取最近几条消息，用于构建 Agent 的短期上下文。"""

    messages = list_messages(user_id, session_id)
    return messages[-limit:]


def update_session_title(user_id: int, session_id: int, title: str) -> None:
    """更新用户会话标题，标题会被限制在 40 个字符以内。"""

    clean_title = title.strip()[:40] or "新对话"
    with db_session() as session:
        chat_session = (
            session.query(ChatSession)
            .filter(ChatSession.id == session_id, ChatSession.user_id == user_id)
            .one_or_none()
        )
        if chat_session:
            chat_session.title = clean_title
            chat_session.updated_at = utc_now()


def add_memory(user_id: int, content: str, source_message_id: int | None = None) -> dict[str, object]:
    """新增一条用户长期记忆，可选关联来源消息。"""

    now = utc_now()
    with db_session() as session:
        memory = Memory(
            user_id=user_id,
            content=content.strip(),
            source_message_id=source_message_id,
            created_at=now,
            updated_at=now,
        )
        session.add(memory)
        session.flush()
        return memory_dict(memory)


def list_memories(user_id: int) -> list[dict[str, object]]:
    """按更新时间倒序列出用户的长期记忆。"""

    with db_session() as session:
        rows = (
            session.query(Memory)
            .filter(Memory.user_id == user_id)
            .order_by(Memory.updated_at.desc())
            .all()
        )
        return [memory_dict(row) for row in rows]


def log_tool_call(
    tool_name: str,
    *,
    user_id: int | None = None,
    session_id: int | None = None,
    input_text: str | None = None,
    output_text: str | None = None,
    status: str = "ok",
    latency_ms: int | None = None,
) -> dict[str, object]:
    """记录一次工具调用，便于后续做审计、统计和排障。"""

    with db_session() as session:
        row = ToolCall(
            user_id=user_id,
            session_id=session_id,
            tool_name=tool_name,
            input_text=input_text,
            output_text=output_text,
            status=status,
            latency_ms=latency_ms,
        )
        session.add(row)
        session.flush()
        return model_to_dict(row, ["id", "user_id", "session_id", "tool_name", "status", "created_at", "updated_at"])


def log_model_call(
    model_name: str,
    *,
    user_id: int | None = None,
    session_id: int | None = None,
    prompt_tokens: int | None = None,
    completion_tokens: int | None = None,
    total_tokens: int | None = None,
    latency_ms: int | None = None,
    status: str = "ok",
    error: str | None = None,
) -> dict[str, object]:
    """记录一次模型调用，便于后续统计成本、耗时和错误率。"""

    with db_session() as session:
        row = ModelCall(
            user_id=user_id,
            session_id=session_id,
            model_name=model_name,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
            status=status,
            error=error,
        )
        session.add(row)
        session.flush()
        return model_to_dict(row, ["id", "user_id", "session_id", "model_name", "status", "created_at", "updated_at"])


def write_audit_log(
    action: str,
    *,
    user_id: int | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    metadata_json: str | None = None,
) -> dict[str, object]:
    """写入一条审计日志，用于记录关键业务动作。"""

    with db_session() as session:
        row = AuditLog(
            user_id=user_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            metadata_json=metadata_json,
        )
        session.add(row)
        session.flush()
        return model_to_dict(row, ["id", "user_id", "action", "target_type", "target_id", "created_at", "updated_at"])


def list_tool_calls(limit: int = 50) -> list[dict[str, object]]:
    """按时间倒序查询最近的工具调用日志。"""

    safe_limit = max(1, min(limit, 200))
    with db_session() as session:
        rows = session.query(ToolCall).order_by(ToolCall.created_at.desc()).limit(safe_limit).all()
        return [
            model_to_dict(
                row,
                [
                    "id",
                    "user_id",
                    "session_id",
                    "tool_name",
                    "input_text",
                    "output_text",
                    "status",
                    "latency_ms",
                    "created_at",
                    "updated_at",
                ],
            )
            for row in rows
        ]


def list_model_calls(limit: int = 50) -> list[dict[str, object]]:
    """按时间倒序查询最近的模型调用日志。"""

    safe_limit = max(1, min(limit, 200))
    with db_session() as session:
        rows = session.query(ModelCall).order_by(ModelCall.created_at.desc()).limit(safe_limit).all()
        return [
            model_to_dict(
                row,
                [
                    "id",
                    "user_id",
                    "session_id",
                    "model_name",
                    "prompt_tokens",
                    "completion_tokens",
                    "total_tokens",
                    "latency_ms",
                    "status",
                    "error",
                    "created_at",
                    "updated_at",
                ],
            )
            for row in rows
        ]


def list_audit_logs(limit: int = 50) -> list[dict[str, object]]:
    """按时间倒序查询最近的审计日志。"""

    safe_limit = max(1, min(limit, 200))
    with db_session() as session:
        rows = session.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(safe_limit).all()
        return [
            model_to_dict(
                row,
                [
                    "id",
                    "user_id",
                    "action",
                    "target_type",
                    "target_id",
                    "metadata_json",
                    "created_at",
                    "updated_at",
                ],
            )
            for row in rows
        ]
