# -*- coding: utf-8 -*-
"""
タスク関連スキーマ (Task Schemas)

バックグラウンドジョブ（解析・OCR等）の状態を追跡するための
レスポンスデータ構造を定義します。
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


# ---------------------------------------------------------------------------
# タスク情報レスポンス
# ---------------------------------------------------------------------------
class TaskResponse(BaseModel):
    """
    バックグラウンドタスクの情報を返すレスポンスモデル

    `tasks` テーブルのレコードをクライアントへ公開する際に使用します。
    - id: タスクの一意識別子（UUID）
    - document_id: 処理対象の文書ID（documents テーブルへの外部キー）
    - task_type: タスク種別（例: "ocr", "tagging", "embedding"）
    - status: タスクの実行ステータス
      （"pending" / "running" / "completed" / "failed"）
    - progress: 進捗率（0〜100 の整数）
    - result: タスク完了時の結果データ（JSON文字列等）。未完了時は None
    - error_message: 失敗時のエラー詳細メッセージ。正常完了時は None
    - created_at: タスクレコードの作成日時
    """

    id: UUID  # タスクの一意識別子
    document_id: UUID  # 対象文書のID
    task_type: str  # タスク種別（"ocr" / "tagging" 等）
    status: str  # 実行ステータス
    progress: int  # 進捗率 (0-100)
    result: str | None  # 完了時の結果（JSON文字列等）
    error_message: str | None  # 失敗時のエラーメッセージ
    created_at: datetime | None  # レコード作成日時

    # SQLAlchemy ORM モデルからの自動変換を有効化
    model_config = {"from_attributes": True}
