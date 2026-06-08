# -*- coding: utf-8 -*-
"""
非同期処理タスクモデル定義モジュール

文書のアップロード後に実行される非同期処理タスクの状態を管理するモデルを
定義します。タスクは以下のステータス遷移を辿ります：

ステータス遷移:
    pending → processing → completed
                        ↘ failed

ステータス説明:
- pending: タスクがキューに投入され、処理待ちの状態
- processing: タスクが実行中（progressで進捗率を追跡）
- completed: タスクが正常に完了
- failed: タスクがエラーにより失敗

タスクタイプ例:
- document_analysis: 文書全体の解析パイプライン
- text_extraction: テキスト抽出処理
- tag_generation: タグ自動生成処理
- embedding_generation: ベクトル埋め込み生成処理（Phase2）

テーブル構成:
- tasks: 非同期処理タスクの状態管理
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID

from app.db.base_class import Base


class Task(Base):
    """
    非同期処理タスクモデル

    文書に対して実行される非同期処理タスクの状態を管理します。
    タスクの進捗（0-100%）、結果（JSON文字列）、エラーメッセージを
    追跡できます。

    resultフィールドにはタスクの実行結果をJSON文字列として格納します。
    格納例:
        {
            "chunks_created": 15,
            "tags_generated": 8,
            "processing_time_seconds": 42.5
        }

    Attributes:
        id: タスクの一意識別子（UUID v4、自動生成）
        document_id: 対象文書のID（documentsテーブルへの外部キー、CASCADE削除）
        task_type: タスクの種別（例: 'document_analysis', 'text_extraction'）
        status: 処理ステータス（pending / processing / completed / failed）
        progress: 進捗率（0〜100の整数値、デフォルト: 0）
        result: タスクの実行結果（JSON文字列、任意）
        error_message: エラー発生時のエラーメッセージ
        created_at: レコード作成日時（タスク作成日時）
        updated_at: レコード更新日時（最終ステータス更新日時）
    """

    __tablename__ = "tasks"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="タスクの一意識別子（UUID v4）",
    )
    document_id = Column(
        UUID(as_uuid=True),
        ForeignKey("documents.document_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="対象文書のID（CASCADE削除対応）",
    )
    task_type = Column(
        String(50),
        nullable=False,
        comment="タスクの種別（例: document_analysis, text_extraction）",
    )
    status = Column(
        String(20),
        default="pending",
        nullable=False,
        index=True,
        comment="処理ステータス（pending / processing / completed / failed）",
    )
    progress = Column(
        Integer,
        default=0,
        nullable=False,
        comment="進捗率（0〜100の整数値）",
    )
    result = Column(
        Text,
        nullable=True,
        comment="タスクの実行結果（JSON文字列）",
    )
    error_message = Column(
        Text,
        nullable=True,
        comment="エラー発生時のエラーメッセージ",
    )
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        comment="タスク作成日時",
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=True,
        comment="最終ステータス更新日時",
    )

    def __repr__(self) -> str:
        return (
            f"<Task(id={self.id}, task_type={self.task_type}, "
            f"status={self.status}, progress={self.progress})>"
        )
