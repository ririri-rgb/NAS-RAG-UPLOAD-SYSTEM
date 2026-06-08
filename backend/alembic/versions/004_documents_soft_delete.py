# -*- coding: utf-8 -*-
"""documents 論理削除カラム追加

Revision ID: 004
Revises: 003
Create Date: 2026-06-06
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = "004"
down_revision = "003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """documents テーブルに論理削除情報を追加する。"""
    op.add_column(
        "documents",
        sa.Column(
            "deleted_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="論理削除日時",
        ),
    )
    op.add_column(
        "documents",
        sa.Column(
            "deleted_by",
            postgresql.UUID(as_uuid=True),
            nullable=True,
            comment="論理削除を実行したユーザーID",
        ),
    )
    op.create_index("ix_documents_deleted_at", "documents", ["deleted_at"])
    op.create_foreign_key(
        "fk_documents_deleted_by_users",
        "documents",
        "users",
        ["deleted_by"],
        ["user_id"],
    )


def downgrade() -> None:
    """documents テーブルから論理削除情報を削除する。"""
    op.drop_constraint("fk_documents_deleted_by_users", "documents", type_="foreignkey")
    op.drop_index("ix_documents_deleted_at", table_name="documents")
    op.drop_column("documents", "deleted_by")
    op.drop_column("documents", "deleted_at")
