# -*- coding: utf-8 -*-
"""Phase2-3: documents.suggested_filename カラム追加

Revision ID: 003
Revises: 002
Create Date: 2025-05-30

Phase2-3で追加されたLLMによるファイル名推論結果を格納するカラム。
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "003"
down_revision = "002_phase2_2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """documents テーブルに suggested_filename カラムを追加"""
    op.add_column(
        "documents",
        sa.Column(
            "suggested_filename",
            sa.Text(),
            nullable=True,
            comment="LLMが推論した推奨ファイル名（Phase2-3）",
        ),
    )


def downgrade() -> None:
    """suggested_filename カラムを削除"""
    op.drop_column("documents", "suggested_filename")
