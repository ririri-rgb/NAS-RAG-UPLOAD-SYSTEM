# -*- coding: utf-8 -*-
"""
document_embedding.py - 文書ベクトル埋め込みモデル定義

AI設計書 §9「保存先推薦アルゴリズム」に準拠:
- document_chunks の各チャンクで計算された Embedding の
  **平均ベクトル (Mean Pooling)** を document_embeddings として保存・利用する。

各文書に対して1レコード。チャンクベクトルの平均（Mean Pooling）を
1024次元ベクトルとして格納する。類似文書検索のキーとして使用。

テーブル構成:
- document_embeddings: 文書単位の平均ベクトル埋め込み
"""

import uuid
from datetime import datetime, timezone

from pgvector.sqlalchemy import Vector
from sqlalchemy import Column, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID

from app.db.base_class import Base


class DocumentEmbedding(Base):
    """
    文書ベクトル埋め込みモデル

    文書チャンク群のベクトルから算出した平均ベクトル（Mean Pooling）を格納する。
    1つの文書に対して1つのレコードが生成される。

    AI設計書 §9 Step1:
    「長文文書を一度にEmbeddingモデルに入力できないため、
     document_chunks の各チャンクで計算された Embedding の
     平均ベクトル (Mean Pooling) を document_embeddings として保存・利用する」

    AI設計書 §11 類似文書検索設計:
    - 検索対象: document_embeddings
    - 検索方式: Cosine Similarity
    - 上位: Top10
    - 閾値: 0.85 以上

    Attributes:
        id: レコードの一意識別子（UUID v4、自動生成）
        document_id: 所属する文書のID（documentsテーブルへの外部キー、CASCADE削除）
        embedding: 平均ベクトル埋め込み（1024次元、bge-m3 Mean Pooling）
        created_at: レコード作成日時
    """

    __tablename__ = "document_embeddings"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="レコードの一意識別子（UUID v4）",
    )
    document_id = Column(
        UUID(as_uuid=True),
        ForeignKey("documents.document_id", ondelete="CASCADE"),
        nullable=False,
        unique=True,  # 1文書につき1レコードの制約
        index=True,
        comment="所属する文書のID（CASCADE削除対応）",
    )
    embedding = Column(
        Vector(1024),
        nullable=False,
        comment="平均ベクトル埋め込み（1024次元、bge-m3 Mean Pooling）",
    )
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        comment="レコード作成日時",
    )

    def __repr__(self) -> str:
        return (
            f"<DocumentEmbedding(id={self.id}, "
            f"document_id={self.document_id})>"
        )
