# -*- coding: utf-8 -*-
"""
類似度検索履歴モデル定義モジュール

文書間の類似度スコアの履歴を格納するモデルを定義します。
類似度は以下の3つのスコアで評価されます：

スコア種別:
- bm25_score: BM25アルゴリズムによるキーワードベースの類似度スコア
- vector_score: ベクトル埋め込みのコサイン類似度スコア（Phase2で実装）
- final_score: 上記2つのスコアを統合した最終的な類似度スコア

このテーブルは文書の重複チェックや関連文書の推薦に使用されます。
source_documentとtarget_documentの組み合わせで、
どの文書ペア間の類似度が計算されたかを記録します。

テーブル構成:
- similarity_history: 文書間の類似度スコア履歴
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Float, ForeignKey
from sqlalchemy.dialects.postgresql import UUID

from app.db.base_class import Base


class SimilarityHistory(Base):
    """
    類似度検索履歴モデル

    2つの文書間で計算された類似度スコアの履歴を格納します。
    source_document（検索元）とtarget_document（検索対象）の関係で、
    各種類似度スコアを記録します。

    Attributes:
        id: 履歴レコードの一意識別子（UUID v4、自動生成）
        source_document: 検索元文書のID（documentsテーブルへの外部キー）
        target_document: 検索対象文書のID（documentsテーブルへの外部キー）
        bm25_score: BM25スコア（キーワードベース類似度、0.0〜、nullは未計算）
        vector_score: ベクトル類似度スコア（コサイン類似度、0.0〜1.0、Phase2で実装）
        final_score: 統合類似度スコア（BM25とベクトルの加重平均等）
        created_at: スコア計算日時
    """

    __tablename__ = "similarity_history"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="履歴レコードの一意識別子（UUID v4）",
    )
    source_document = Column(
        UUID(as_uuid=True),
        ForeignKey("documents.document_id"),
        nullable=False,
        index=True,
        comment="検索元文書のID",
    )
    target_document = Column(
        UUID(as_uuid=True),
        ForeignKey("documents.document_id"),
        nullable=False,
        index=True,
        comment="検索対象文書のID",
    )
    bm25_score = Column(
        Float,
        nullable=True,
        comment="BM25スコア（キーワードベース類似度）",
    )
    vector_score = Column(
        Float,
        nullable=True,
        comment="ベクトル類似度スコア（コサイン類似度、Phase2で実装）",
    )
    final_score = Column(
        Float,
        nullable=True,
        comment="統合類似度スコア（BM25とベクトルの加重平均等）",
    )
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        comment="スコア計算日時",
    )

    def __repr__(self) -> str:
        return (
            f"<SimilarityHistory(id={self.id}, "
            f"source={self.source_document}, "
            f"target={self.target_document}, "
            f"final_score={self.final_score})>"
        )
