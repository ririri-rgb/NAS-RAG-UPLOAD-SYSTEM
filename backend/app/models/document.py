# -*- coding: utf-8 -*-
"""
文書（ドキュメント）モデル定義モジュール

アップロードされた文書のメタデータを格納するモデルを定義します。
文書はアップロードから解析完了まで、以下のステータス遷移を辿ります：

ステータス遷移:
    uploading → analyzing → completed
                         ↘ error

ステータス説明:
- uploading: ファイルアップロード中
- analyzing: AI解析処理中（OCR、テキスト抽出、タグ生成等）
- completed: 全処理完了、検索可能状態
- error: 処理中にエラーが発生

テーブル構成:
- documents: 文書メタデータ（ファイル名、パス、サイズ、ハッシュ等）
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID

from app.db.base_class import Base


class Document(Base):
    """
    文書メタデータモデル

    アップロードされた文書ファイルに関するメタデータを格納します。
    ファイル本体はファイルシステム上に保存され、このテーブルには
    ファイルパスやハッシュ値などのメタ情報のみを保持します。

    hash_valueにはSHA-256ハッシュを格納し、同一ファイルの
    重複アップロードを検出するために使用します。

    Attributes:
        document_id: 文書の一意識別子（UUID v4、自動生成）
        file_name: アップロード時の元ファイル名
        file_path: サーバー上のファイル保存パス（絶対パスまたは相対パス）
        folder_path: NAS上のフォルダパス（任意）
        file_size: ファイルサイズ（バイト単位）
        hash_value: ファイルのSHA-256ハッシュ値（重複検出用、ユニーク制約）
        file_type: ファイルのMIMEタイプまたは拡張子（例: 'application/pdf'）
        status: 処理ステータス（uploading / analyzing / completed / error）
        error_message: エラー発生時のエラーメッセージ
        department_id: 文書が属する部署のID（将来の拡張用、nullable）
        user_id: アップロードしたユーザーのID（usersテーブルへの外部キー）
        created_at: レコード作成日時（アップロード日時）
        updated_at: レコード更新日時
    """

    __tablename__ = "documents"

    document_id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="文書の一意識別子（UUID v4）",
    )
    file_name = Column(
        Text,
        nullable=False,
        comment="アップロード時の元ファイル名",
    )
    file_path = Column(
        Text,
        nullable=False,
        comment="サーバー上のファイル保存パス",
    )
    folder_path = Column(
        Text,
        nullable=True,
        comment="NAS上のフォルダパス（任意）",
    )
    file_size = Column(
        BigInteger,
        nullable=True,
        comment="ファイルサイズ（バイト単位）",
    )
    hash_value = Column(
        Text,
        unique=True,
        nullable=True,
        comment="ファイルのSHA-256ハッシュ値（重複検出用）",
    )
    file_type = Column(
        Text,
        nullable=True,
        comment="ファイルのMIMEタイプまたは拡張子（例: application/pdf）",
    )
    suggested_filename = Column(
        Text,
        nullable=True,
        comment="LLMが推論した推奨ファイル名（Phase2-3）",
    )
    deleted_at = Column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
        comment="論理削除日時",
    )
    deleted_by = Column(
        UUID(as_uuid=True),
        ForeignKey("users.user_id"),
        nullable=True,
        comment="論理削除を実行したユーザーID",
    )
    status = Column(
        String(20),
        default="uploading",
        nullable=False,
        index=True,
        comment="処理ステータス（uploading / analyzing / completed / error）",
    )
    error_message = Column(
        Text,
        nullable=True,
        comment="エラー発生時のエラーメッセージ",
    )
    department_id = Column(
        UUID(as_uuid=True),
        nullable=True,
        comment="文書が属する部署のID（将来の拡張用）",
    )
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.user_id"),
        nullable=True,
        comment="アップロードしたユーザーのID",
    )
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        comment="レコード作成日時（アップロード日時）",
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
            f"<Document(document_id={self.document_id}, "
            f"file_name={self.file_name}, status={self.status})>"
        )
