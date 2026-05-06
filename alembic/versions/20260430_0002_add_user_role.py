"""给用户表增加角色字段

Revision ID: 20260430_0002
Revises: 20260430_0001
Create Date: 2026-04-30
"""

from __future__ import annotations

from alembic import context, op
import sqlalchemy as sa


revision = "20260430_0002"
down_revision = "20260430_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """增加 role 字段，并把已有库中的首个用户设为管理员。"""

    op.add_column(
        "users",
        sa.Column("role", sa.String(length=32), nullable=False, server_default="user"),
    )
    op.create_index("ix_users_role", "users", ["role"])

    connection = op.get_bind()
    first_user_id = connection.execute(sa.text("SELECT id FROM users ORDER BY id ASC LIMIT 1")).scalar()
    if first_user_id is not None:
        connection.execute(sa.text("UPDATE users SET role = 'admin' WHERE id = :user_id"), {"user_id": first_user_id})

    if context.get_context().dialect.name != "sqlite":
        op.alter_column("users", "role", server_default=None)


def downgrade() -> None:
    """回滚 role 字段。"""

    op.drop_index("ix_users_role", table_name="users")
    op.drop_column("users", "role")
