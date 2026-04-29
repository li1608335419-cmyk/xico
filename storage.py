"""SQLite storage for users, sessions, messages, and memories."""

from __future__ import annotations

import hashlib
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent
DB_PATH = ROOT_DIR / "xico.db"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                display_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS auth_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                token TEXT NOT NULL UNIQUE,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS chat_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                content TEXT NOT NULL,
                source_message_id INTEGER REFERENCES chat_messages(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 210_000)
    return f"pbkdf2_sha256$210000${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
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


def row_to_dict(row: sqlite3.Row | None) -> dict[str, object] | None:
    return dict(row) if row else None


def create_user(email: str, password: str, display_name: str | None = None) -> dict[str, object]:
    clean_email = email.strip().lower()
    name = (display_name or clean_email.split("@", 1)[0] or "xico 用户").strip()
    with connect() as conn:
        conn.execute(
            "INSERT INTO users (email, display_name, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (clean_email, name, hash_password(password), utc_now()),
        )
        row = conn.execute(
            "SELECT id, email, display_name, created_at FROM users WHERE email = ?",
            (clean_email,),
        ).fetchone()
        return dict(row)


def authenticate_user(email: str, password: str) -> dict[str, object] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE email = ?",
            (email.strip().lower(),),
        ).fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            return None
        return {
            "id": row["id"],
            "email": row["email"],
            "display_name": row["display_name"],
            "created_at": row["created_at"],
        }


def create_auth_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(days=14)
    with connect() as conn:
        conn.execute(
            "INSERT INTO auth_sessions (user_id, token, expires_at, created_at) VALUES (?, ?, ?, ?)",
            (user_id, token, expires_at.isoformat(), utc_now()),
        )
    return token


def get_user_by_token(token: str | None) -> dict[str, object] | None:
    if not token:
        return None
    with connect() as conn:
        row = conn.execute(
            """
            SELECT users.id, users.email, users.display_name, users.created_at
            FROM auth_sessions
            JOIN users ON users.id = auth_sessions.user_id
            WHERE auth_sessions.token = ? AND auth_sessions.expires_at > ?
            """,
            (token, utc_now()),
        ).fetchone()
        return row_to_dict(row)


def delete_auth_session(token: str | None) -> None:
    if not token:
        return
    with connect() as conn:
        conn.execute("DELETE FROM auth_sessions WHERE token = ?", (token,))


def create_chat_session(user_id: int, title: str = "新对话") -> dict[str, object]:
    now = utc_now()
    with connect() as conn:
        cursor = conn.execute(
            "INSERT INTO chat_sessions (user_id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (user_id, title, now, now),
        )
        session_id = cursor.lastrowid
        row = conn.execute(
            "SELECT * FROM chat_sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        return dict(row)


def list_chat_sessions(user_id: int) -> list[dict[str, object]]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT id, title, created_at, updated_at
            FROM chat_sessions
            WHERE user_id = ?
            ORDER BY updated_at DESC
            """,
            (user_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def get_chat_session(user_id: int, session_id: int) -> dict[str, object] | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM chat_sessions WHERE id = ? AND user_id = ?",
            (session_id, user_id),
        ).fetchone()
        return row_to_dict(row)


def delete_chat_session(user_id: int, session_id: int) -> bool:
    with connect() as conn:
        cursor = conn.execute(
            "DELETE FROM chat_sessions WHERE id = ? AND user_id = ?",
            (session_id, user_id),
        )
        return cursor.rowcount > 0


def add_message(session_id: int, role: str, content: str) -> dict[str, object]:
    now = utc_now()
    with connect() as conn:
        cursor = conn.execute(
            "INSERT INTO chat_messages (session_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (session_id, role, content, now),
        )
        conn.execute(
            "UPDATE chat_sessions SET updated_at = ? WHERE id = ?",
            (now, session_id),
        )
        row = conn.execute(
            "SELECT * FROM chat_messages WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
        return dict(row)


def list_messages(user_id: int, session_id: int) -> list[dict[str, object]]:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT chat_messages.id, chat_messages.role, chat_messages.content, chat_messages.created_at
            FROM chat_messages
            JOIN chat_sessions ON chat_sessions.id = chat_messages.session_id
            WHERE chat_sessions.id = ? AND chat_sessions.user_id = ?
            ORDER BY chat_messages.id ASC
            """,
            (session_id, user_id),
        ).fetchall()
        return [dict(row) for row in rows]


def recent_messages_for_context(user_id: int, session_id: int, limit: int = 8) -> list[dict[str, object]]:
    messages = list_messages(user_id, session_id)
    return messages[-limit:]


def update_session_title(user_id: int, session_id: int, title: str) -> None:
    clean_title = title.strip()[:40] or "新对话"
    with connect() as conn:
        conn.execute(
            "UPDATE chat_sessions SET title = ?, updated_at = ? WHERE id = ? AND user_id = ?",
            (clean_title, utc_now(), session_id, user_id),
        )


def add_memory(user_id: int, content: str, source_message_id: int | None = None) -> dict[str, object]:
    now = utc_now()
    with connect() as conn:
        cursor = conn.execute(
            """
            INSERT INTO memories (user_id, content, source_message_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, content.strip(), source_message_id, now, now),
        )
        row = conn.execute("SELECT * FROM memories WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return dict(row)


def list_memories(user_id: int) -> list[dict[str, object]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, content, created_at, updated_at FROM memories WHERE user_id = ? ORDER BY updated_at DESC",
            (user_id,),
        ).fetchall()
        return [dict(row) for row in rows]
