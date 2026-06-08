# -*- coding: utf-8 -*-
"""
タスクリポジトリ (Task Repository)

`tasks` テーブルに対する CRUD 操作をカプセル化するリポジトリクラスです。
バックグラウンドジョブ（OCR・タグ付け・埋め込み等）の進捗状態を
データベースで追跡・管理するためのデータアクセス層を提供します。

設計方針:
- Repository パターンに従い、DB操作ロジックをサービス層から分離
- SQLAlchemy 2.x の select() ベースのクエリを使用（旧 Query API は不使用）
- セッション管理は呼び出し元（サービス層 / Dependency Injection）に委譲
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.task import Task


class TaskRepository:
    """
    タスクモデルに対する CRUD 操作を提供するリポジトリクラス

    バックグラウンドジョブの作成、ステータス更新、
    文書に紐づくタスクの検索などを行います。
    """

    # -------------------------------------------------------------------
    # 取得系メソッド
    # -------------------------------------------------------------------

    @staticmethod
    def get_by_id(db: Session, task_id: UUID) -> Task | None:
        """
        タスクIDで1件取得する

        Args:
            db: SQLAlchemy データベースセッション
            task_id: 検索対象のタスクID（UUID）

        Returns:
            該当するタスクモデルインスタンス。見つからない場合は None
        """
        stmt = select(Task).where(Task.id == task_id)
        return db.execute(stmt).scalars().first()

    @staticmethod
    def get_by_document_id(db: Session, document_id: UUID) -> list[Task]:
        """
        特定の文書に紐づく全タスクを取得する

        1つの文書に対して複数のタスク（OCR, タグ付け等）が
        登録されることがあるため、リストで返却します。
        作成日時の昇順でソートして返します。

        Args:
            db: SQLAlchemy データベースセッション
            document_id: 対象文書のID（UUID）

        Returns:
            タスクモデルインスタンスのリスト（作成日時昇順）
        """
        stmt = (
            select(Task)
            .where(Task.document_id == document_id)
            .order_by(Task.created_at.asc())
        )
        return list(db.execute(stmt).scalars().all())

    @staticmethod
    def get_latest_by_document_id(
        db: Session, document_id: UUID
    ) -> Task | None:
        """
        特定の文書に紐づく最新のタスクを1件取得する

        ステータス取得 API (API-06) で、文書の最新の処理状況を
        確認する際に使用します。作成日時の降順で最初の1件を返します。

        Args:
            db: SQLAlchemy データベースセッション
            document_id: 対象文書のID（UUID）

        Returns:
            最新のタスクモデルインスタンス。タスクが無い場合は None
        """
        stmt = (
            select(Task)
            .where(Task.document_id == document_id)
            .order_by(Task.created_at.desc())  # 最新のタスクを先頭に
            .limit(1)  # 1件のみ取得
        )
        return db.execute(stmt).scalars().first()

    # -------------------------------------------------------------------
    # 作成メソッド
    # -------------------------------------------------------------------

    @staticmethod
    def create(db: Session, document_id: UUID, task_type: str) -> Task:
        """
        新規タスクレコードをデータベースに作成する

        バックグラウンドジョブの開始時に呼び出され、
        タスクの初期状態を DB に記録します。

        Args:
            db: SQLAlchemy データベースセッション
            document_id: 処理対象の文書ID（documents テーブルへの外部キー）
            task_type: タスクの種別（例: "ocr", "tagging", "embedding"）

        Returns:
            作成されたタスクモデルインスタンス（DB上のIDが採番済み）
        """
        db_task = Task(
            document_id=document_id,
            task_type=task_type,
            status="pending",  # 初期ステータス: 待機中
            progress=0,  # 初期進捗率: 0%
        )
        db.add(db_task)
        db.flush()  # UUID の採番を確定
        db.refresh(db_task)  # DB の最新状態をインスタンスに反映
        return db_task

    # -------------------------------------------------------------------
    # 更新メソッド
    # -------------------------------------------------------------------

    @staticmethod
    def update_status(
        db: Session,
        task: Task,
        status: str,
        progress: int = 0,
        result: str | None = None,
        error_message: str | None = None,
    ) -> Task:
        """
        タスクの実行ステータスと進捗情報を更新する

        バックグラウンドジョブの進行に応じて呼び出され、
        進捗率・結果・エラー情報を更新します。

        ステータス遷移の例:
          "pending" → "running" → "completed"
          "pending" → "running" → "failed"

        Args:
            db: SQLAlchemy データベースセッション
            task: 更新対象のタスクモデルインスタンス（事前に取得済み）
            status: 新しいステータス値
              （"pending" / "running" / "completed" / "failed"）
            progress: 進捗率（0〜100）。デフォルトは 0
            result: タスク完了時の結果データ（JSON文字列等）。未完了時は None
            error_message: 失敗時のエラー詳細メッセージ。正常時は None

        Returns:
            更新後のタスクモデルインスタンス
        """
        task.status = status
        task.progress = progress
        task.result = result
        task.error_message = error_message
        db.flush()
        db.refresh(task)
        return task
