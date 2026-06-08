# -*- coding: utf-8 -*-
"""
文書チャンク（分割テキスト）モデル定義モジュール

文書をテキスト抽出・分割した結果であるチャンクを格納するモデルを定義します。
各チャンクは元の文書内での順序（chunk_index）と本文（content）を持ちます。

将来的にはPhase2-2でbge-m3モデルを使用してチャンクごとの
ベクトル埋め込み（embedding）を生成し、ベクトル類似度検索に利用します。
現段階（Phase1）ではembeddingカラムの定義のみ行い、実際の生成処理は
実装しません。

テーブル構成:
- document_chunks: 文書チャンク（分割テキストとベクトル埋め込み）
"""

import uuid
from datetime import datetime, timezone

from pgvector.sqlalchemy import Vector
from sqlalchemy import Column, DateTime, ForeignKey, Integer, Text
from sqlalchemy.dialects.postgresql import UUID

from app.db.base_class import Base


class DocumentChunk(Base):
    """
    文書チャンクモデル

    文書から抽出・分割されたテキストチャンクを格納します。
    1つの文書は複数のチャンクに分割され、それぞれにインデックス番号が
    付与されます。

    embeddingカラムはpgvectorのVector型（1024次元）を使用し、
    Phase2-2でbge-m3モデルにより生成されるベクトル埋め込みを格納します。
    Phase1の段階ではNULLのままとなります。

    Attributes:
        id: チャンクの一意識別子（UUID v4、自動生成）
        document_id: 所属する文書のID（documentsテーブルへの外部キー、CASCADE削除）
        chunk_index: 文書内でのチャンク順序番号（0始まり）
        content: チャンクのテキスト本文
        embedding: ベクトル埋め込み（1024次元、Phase2-2でbge-m3により生成）
        created_at: レコード作成日時
    """

    __tablename__ = "document_chunks"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="チャンクの一意識別子（UUID v4）",
    )
    document_id = Column(
        UUID(as_uuid=True),
        ForeignKey("documents.document_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="所属する文書のID（CASCADE削除対応）",
    )
    chunk_index = Column(
        Integer,
        nullable=False,
        comment="文書内でのチャンク順序番号（0始まり）",
    )
    content = Column(
        Text,
        nullable=False,
        comment="チャンクのテキスト本文",
    )
    # -------------------------------------------------------------------------
    # ベクトル埋め込みカラム（Phase2-2で使用）
    # -------------------------------------------------------------------------
    # Phase2-2でbge-m3モデルを使用してチャンクテキストから1024次元の
    # ベクトル埋め込みを生成し、このカラムに格納します。
    # pgvectorのVector型を使用し、コサイン類似度等によるベクトル検索が可能です。
    # Phase1の段階ではNULLのままとなります。
    embedding = Column(
        Vector(1024),
        nullable=True,
        comment="ベクトル埋め込み（1024次元、Phase2-2でbge-m3により生成）",
    )
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        comment="レコード作成日時",
    )

    def __repr__(self) -> str:
        return (
            f"<DocumentChunk(id={self.id}, "
            f"document_id={self.document_id}, "
            f"chunk_index={self.chunk_index})>"
        )
