"""Phase2-2 Embedding/Search マイグレーション

Revision ID: 002_phase2_2
Revises: 001_initial
Create Date: 2026-05-29

変更内容:
- document_embeddings テーブルの新規作成（Mean Pooling ベクトル保存用）
- document_chunks.embedding への HNSW インデックス付与
- document_embeddings.embedding への HNSW インデックス付与
- pg_trgm 拡張の有効化（BM25近似検索用）
- document_chunks.content への GIN trigram インデックス付与
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

# revision identifiers
revision: str = "002_phase2_2"
down_revision: Union[str, None] = "001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Phase2-2 テーブル・インデックスを作成する"""

    # ---- document_embeddings テーブル ----
    # AI設計書 §9: Mean Pooling ベクトルを保存
    op.create_table(
        "document_embeddings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "document_id",
            sa.Uuid(),
            sa.ForeignKey("documents.document_id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("embedding", Vector(1024), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
        ),
    )

    # ---- pgvector HNSW インデックス ----
    # ER図設計 §15: hnsw (embedding vector_cosine_ops)

    # document_chunks.embedding 用 HNSW インデックス
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_chunk_embedding_hnsw "
        "ON document_chunks "
        "USING hnsw (embedding vector_cosine_ops)"
    )

    # document_embeddings.embedding 用 HNSW インデックス
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_doc_embedding_hnsw "
        "ON document_embeddings "
        "USING hnsw (embedding vector_cosine_ops)"
    )

    # ---- pg_trgm 拡張の有効化（BM25近似検索用）----
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    # document_chunks.content への GIN trigram インデックス
    # 日本語テキストの部分一致検索を高速化
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_chunk_content_trgm "
        "ON document_chunks "
        "USING gin (content gin_trgm_ops)"
    )

    # document_embeddings テーブルの document_id インデックス
    op.create_index(
        "ix_document_embeddings_document_id",
        "document_embeddings",
        ["document_id"],
    )


def downgrade() -> None:
    """Phase2-2 テーブル・インデックスを削除する"""

    # インデックス削除
    op.execute("DROP INDEX IF EXISTS idx_chunk_content_trgm")
    op.execute("DROP INDEX IF EXISTS idx_doc_embedding_hnsw")
    op.execute("DROP INDEX IF EXISTS idx_chunk_embedding_hnsw")

    # document_embeddings テーブル削除
    op.drop_table("document_embeddings")

    # pg_trgm 拡張は他のテーブルでも使用される可能性があるため残す
    # op.execute("DROP EXTENSION IF EXISTS pg_trgm")
