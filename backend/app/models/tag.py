# -*- coding: utf-8 -*-
"""
タグモデル定義モジュール

文書に付与されるタグ情報を格納するモデルを定義します。
タグは「動的タグ」と「静的タグ」の2種類に分類されます。

動的タグ（DynamicTag）:
    LLMやユーザーによって随時追加・更新されるキーバリュー形式のタグです。
    承認フローやバージョン管理に対応しています。
    例: {"tag_name": "カテゴリ", "tag_value": "技術文書"}

静的タグ（StaticTag）:
    文書のアップロード時や初期解析時に一括で付与されるJSON形式のタグです。
    ファイル属性やメタデータなど、変更頻度の低い情報を格納します。
    例: {"author": "田中太郎", "department": "技術部", "pages": 42}

テーブル構成:
- dynamic_tags: 動的タグ（キーバリュー形式、個別管理）
- static_tags: 静的タグ（JSON形式、一括管理）
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID

from app.db.base_class import Base


class DynamicTag(Base):
    """
    動的タグモデル

    文書に対してキーバリュー形式で付与される動的なタグを格納します。
    タグはLLMによる自動生成やユーザーの手動入力で作成され、
    承認フロー（approval_status）やバージョン管理（version）に対応しています。

    Attributes:
        id: タグの一意識別子（UUID v4、自動生成）
        document_id: 対象文書のID（documentsテーブルへの外部キー、CASCADE削除）
        tag_name: タグのキー名（例: 'カテゴリ', '重要度', 'プロジェクト'）
        tag_value: タグの値（例: '技術文書', '高', 'ProjectX'）
        created_by: タグを作成した主体（例: 'llm', 'user:tanaka', 'system'）
        version: タグのバージョン（例: 'v1', 'v2'）
        approval_status: 承認状態（例: 'pending', 'approved', 'rejected'）
        created_at: レコード作成日時
        updated_at: レコード更新日時
    """

    __tablename__ = "dynamic_tags"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="タグの一意識別子（UUID v4）",
    )
    document_id = Column(
        UUID(as_uuid=True),
        ForeignKey("documents.document_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="対象文書のID（CASCADE削除対応）",
    )
    tag_name = Column(
        Text,
        nullable=False,
        comment="タグのキー名（例: カテゴリ, 重要度）",
    )
    tag_value = Column(
        Text,
        nullable=False,
        comment="タグの値（例: 技術文書, 高）",
    )
    created_by = Column(
        Text,
        nullable=True,
        comment="タグ作成者（例: llm, user:tanaka, system）",
    )
    version = Column(
        Text,
        nullable=True,
        comment="タグのバージョン（例: v1, v2）",
    )
    approval_status = Column(
        Text,
        nullable=True,
        comment="承認状態（pending / approved / rejected）",
    )
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        comment="レコード作成日時",
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=True,
        comment="レコード更新日時",
    )

    def __repr__(self) -> str:
        return (
            f"<DynamicTag(id={self.id}, "
            f"tag_name={self.tag_name}, tag_value={self.tag_value})>"
        )


class StaticTag(Base):
    """
    静的タグモデル

    文書のアップロード時や初期解析時に一括で付与されるJSON形式のタグを
    格納します。ファイル属性やメタデータなど、変更頻度の低い情報を
    1つのJSONオブジェクトとしてまとめて保持します。

    tag_dataの格納例:
        {
            "author": "田中太郎",
            "department": "技術部",
            "pages": 42,
            "language": "ja",
            "file_format": "PDF 1.7"
        }

    Attributes:
        id: タグの一意識別子（UUID v4、自動生成）
        document_id: 対象文書のID（documentsテーブルへの外部キー、CASCADE削除）
        tag_data: 静的タグのJSON文字列（全タグ情報をまとめて格納）
        created_at: レコード作成日時
    """

    __tablename__ = "static_tags"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="タグの一意識別子（UUID v4）",
    )
    document_id = Column(
        UUID(as_uuid=True),
        ForeignKey("documents.document_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="対象文書のID（CASCADE削除対応）",
    )
    tag_data = Column(
        Text,
        nullable=True,
        comment="静的タグのJSON文字列（全タグ情報をまとめて格納）",
    )
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        comment="レコード作成日時",
    )

    def __repr__(self) -> str:
        return f"<StaticTag(id={self.id}, document_id={self.document_id})>"
