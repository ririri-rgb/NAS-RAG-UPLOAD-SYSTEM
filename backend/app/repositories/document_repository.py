# -*- coding: utf-8 -*-
"""
文書リポジトリ (Document Repository)

`documents` テーブルに対する CRUD 操作をカプセル化するリポジトリクラスです。
文書のアップロード・保存・ステータス更新・重複検出など、
文書ライフサイクル全般のデータアクセスを担当します。

設計方針:
- Repository パターンに従い、DB操作ロジックをサービス層から分離
- SQLAlchemy 2.x の select() ベースのクエリを使用（旧 Query API は不使用）
- セッション管理は呼び出し元（サービス層 / Dependency Injection）に委譲
"""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import Document


class DocumentRepository:
    """
    文書モデルに対する CRUD 操作を提供するリポジトリクラス

    ファイルのアップロード記録、NAS保存情報の更新、
    ステータス管理、ハッシュによる重複検出などを行います。
    """

    # -------------------------------------------------------------------
    # 取得系メソッド
    # -------------------------------------------------------------------

    @staticmethod
    def get_by_id(
        db: Session,
        document_id: UUID,
        include_deleted: bool = False,
    ) -> Document | None:
        """
        文書IDで1件取得する

        Args:
            db: SQLAlchemy データベースセッション
            document_id: 検索対象の文書ID（UUID）

        Returns:
            該当する文書モデルインスタンス。見つからない場合は None
        """
        stmt = select(Document).where(Document.document_id == document_id)
        if not include_deleted:
            stmt = stmt.where(Document.deleted_at.is_(None))
        return db.execute(stmt).scalars().first()

    @staticmethod
    def get_all(
        db: Session,
        user_id: UUID | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[Document]:
        """
        文書一覧を取得する（オプションでユーザーIDフィルタ + ページネーション）

        user_id を指定した場合、そのユーザーがアップロードした文書のみ返却します。
        テナント分離（部門単位のアクセス制御）の基礎となるフィルタリングです。

        Args:
            db: SQLAlchemy データベースセッション
            user_id: フィルタ条件のユーザーID（None の場合は全件取得）
            skip: 先頭からスキップする件数（オフセット）
            limit: 取得する最大件数（デフォルト100件）

        Returns:
            文書モデルインスタンスのリスト
        """
        # ベースクエリの構築
        stmt = select(Document).where(Document.deleted_at.is_(None))

        # ユーザーIDによるフィルタリング（指定時のみ適用）
        if user_id is not None:
            stmt = stmt.where(Document.user_id == user_id)

        # ページネーション適用
        stmt = stmt.offset(skip).limit(limit)
        return list(db.execute(stmt).scalars().all())

    @staticmethod
    def get_by_hash(
        db: Session,
        hash_value: str,
        include_deleted: bool = False,
    ) -> Document | None:
        """
        ファイルハッシュ値で既存文書を検索する（重複アップロード検出用）

        同一ファイルの再アップロードを検出するために、
        SHA-256 等のハッシュ値でマッチングを行います。

        Args:
            db: SQLAlchemy データベースセッション
            hash_value: ファイルの SHA-256 ハッシュ値

        Returns:
            該当する文書モデルインスタンス。見つからない場合は None
        """
        stmt = select(Document).where(Document.hash_value == hash_value)
        if not include_deleted:
            stmt = stmt.where(Document.deleted_at.is_(None))
        return db.execute(stmt).scalars().first()

    # -------------------------------------------------------------------
    # 作成メソッド
    # -------------------------------------------------------------------

    @staticmethod
    def create(
        db: Session,
        file_name: str,
        file_path: str,
        file_size: int,
        file_type: str | None,
        hash_value: str,
        user_id: UUID | None = None,
    ) -> Document:
        """
        新規文書レコードをデータベースに作成する（アップロード時）

        ファイルが一時ディレクトリに保存された直後に呼び出され、
        メタデータを DB に記録します。初期ステータスは "uploading" です。

        Args:
            db: SQLAlchemy データベースセッション
            file_name: アップロードされたオリジナルファイル名
            file_path: 一時保存先のファイルパス
            file_size: ファイルサイズ（バイト）
            file_type: MIME タイプまたは拡張子（不明時は None）
            hash_value: ファイルの SHA-256 ハッシュ値（重複検出用）
            user_id: アップロードしたユーザーのID（認証済みの場合）

        Returns:
            作成された文書モデルインスタンス（DB上のIDが採番済み）
        """
        db_document = Document(
            file_name=file_name,
            file_path=file_path,
            file_size=file_size,
            file_type=file_type,
            hash_value=hash_value,
            user_id=user_id,
            status="uploading",  # 初期ステータス: アップロード中
        )
        db.add(db_document)
        db.flush()  # UUID の採番を確定
        db.refresh(db_document)  # DB の最新状態をインスタンスに反映
        return db_document

    # -------------------------------------------------------------------
    # 更新系メソッド
    # -------------------------------------------------------------------

    @staticmethod
    def update_status(
        db: Session,
        document: Document,
        status: str,
        error_message: str | None = None,
    ) -> Document:
        """
        文書の処理ステータスを更新する

        バックグラウンドジョブの進行に応じてステータスを遷移させます。
        ステータス値の例: "uploading" → "analyzing" → "completed" / "error"

        Args:
            db: SQLAlchemy データベースセッション
            document: 更新対象の文書モデルインスタンス（事前に取得済み）
            status: 新しいステータス値
            error_message: エラー発生時の詳細メッセージ（正常時は None）

        Returns:
            更新後の文書モデルインスタンス
        """
        document.status = status
        document.error_message = error_message
        db.flush()
        db.refresh(document)
        return document

    @staticmethod
    def update_save_info(
        db: Session,
        document: Document,
        folder_path: str,
        file_name: str,
        file_path: str,
    ) -> Document:
        """
        NAS 本保存後に文書の保存情報を更新する (API-04)

        一時ディレクトリから NAS へファイルが移動された後に呼び出され、
        保存先の情報を DB に記録します。

        Args:
            db: SQLAlchemy データベースセッション
            document: 更新対象の文書モデルインスタンス
            folder_path: 論理的な保存先フォルダパス（例: "A社/設計"）
            file_name: 保存時のファイル名（リネームされた場合に反映）
            file_path: NAS 上の実体ファイルのフルパス

        Returns:
            更新後の文書モデルインスタンス
        """
        document.folder_path = folder_path  # 論理フォルダパス
        document.file_name = file_name  # 保存後のファイル名
        document.file_path = file_path  # NAS 上の実ファイルパス
        db.flush()
        db.refresh(document)
        return document

    @staticmethod
    def soft_delete(
        db: Session,
        document: Document,
        deleted_by: UUID | None = None,
    ) -> Document:
        """
        文書を論理削除する。

        ファイル本体や関連チャンク・タグは残し、API上から辿れないよう
        deleted_at を設定する。hash_value はユニーク制約を解放し、
        同一ファイルの再アップロードを可能にする。
        """
        now = datetime.now(timezone.utc)
        document.deleted_at = now
        document.deleted_by = deleted_by
        document.updated_at = now
        if document.hash_value:
            document.hash_value = f"deleted:{document.document_id}:{document.hash_value}"
        db.flush()
        db.refresh(document)
        return document

    @staticmethod
    def extract_original_hash(document: Document) -> str:
        """論理削除時に退避したhash_valueから元のハッシュを取り出す。"""
        prefix = f"deleted:{document.document_id}:"
        if document.hash_value and document.hash_value.startswith(prefix):
            return document.hash_value[len(prefix):]
        return document.hash_value or ""

    @staticmethod
    def restore(
        db: Session,
        document: Document,
        restored_hash_value: str,
    ) -> Document:
        """論理削除済み文書を復元する。"""
        now = datetime.now(timezone.utc)
        document.deleted_at = None
        document.deleted_by = None
        document.hash_value = restored_hash_value
        document.updated_at = now
        db.flush()
        db.refresh(document)
        return document
