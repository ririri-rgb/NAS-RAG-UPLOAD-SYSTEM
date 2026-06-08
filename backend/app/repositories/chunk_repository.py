# -*- coding: utf-8 -*-
"""
チャンクリポジトリ (Chunk Repository)

`document_chunks` テーブルに対する CRUD 操作をカプセル化するリポジトリクラスです。
文書から抽出・分割されたテキストチャンクのデータアクセス層を提供します。

設計方針:
- Repository パターンに従い、DB操作ロジックをサービス層から分離
- SQLAlchemy 2.x の select() ベースのクエリを使用（旧 Query API は不使用）
- セッション管理は呼び出し元（サービス層 / Dependency Injection）に委譲
- TaskRepository と同一のパターン（@staticmethod、flush/refresh）を踏襲
"""

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.chunk import DocumentChunk


class ChunkRepository:
    """
    文書チャンクモデルに対する CRUD 操作を提供するリポジトリクラス

    チャンクの作成（単件・一括）、文書IDによる取得・削除を行います。
    ベクトル埋め込み（embedding）の生成・更新は Phase2-2 で別途実装するため、
    本クラスでは扱いません。
    """

    # -------------------------------------------------------------------
    # 作成メソッド
    # -------------------------------------------------------------------

    @staticmethod
    def create(
        db: Session,
        document_id: UUID,
        chunk_index: int,
        content: str,
    ) -> DocumentChunk:
        """
        新規チャンクレコードを1件作成する

        指定された文書IDに紐づくチャンクを1件データベースに登録します。
        チャンクの順序番号（chunk_index）は呼び出し側で指定します。

        Args:
            db: SQLAlchemy データベースセッション
            document_id: 所属する文書のID（documents テーブルへの外部キー）
            chunk_index: 文書内でのチャンク順序番号（0始まり）
            content: チャンクのテキスト本文

        Returns:
            作成された DocumentChunk モデルインスタンス（DB上のIDが採番済み）
        """
        # モデルインスタンスを生成し、セッションに追加
        db_chunk = DocumentChunk(
            document_id=document_id,
            chunk_index=chunk_index,
            content=content,
        )
        db.add(db_chunk)
        db.flush()  # UUID の採番を確定（コミットは呼び出し元に委譲）
        db.refresh(db_chunk)  # DB の最新状態をインスタンスに反映
        return db_chunk

    @staticmethod
    def create_bulk(
        db: Session,
        document_id: UUID,
        chunks: list[str],
    ) -> list[DocumentChunk]:
        """
        複数のチャンクレコードを一括作成する

        テキスト分割処理の結果として得られた複数のチャンク文字列を、
        0始まりの連番インデックスを自動付与しながらまとめて登録します。

        Args:
            db: SQLAlchemy データベースセッション
            document_id: 所属する文書のID（documents テーブルへの外部キー）
            chunks: チャンクテキストのリスト（リスト順がそのまま chunk_index に対応）

        Returns:
            作成された DocumentChunk モデルインスタンスのリスト
            （chunk_index 昇順、各インスタンスはDB上のIDが採番済み）
        """
        # 全チャンクのモデルインスタンスを生成
        db_chunks: list[DocumentChunk] = []
        for index, content in enumerate(chunks):
            db_chunk = DocumentChunk(
                document_id=document_id,
                chunk_index=index,  # 0始まりの連番を自動付与
                content=content,
            )
            db_chunks.append(db_chunk)

        # 一括でセッションに追加（バルクインサートの効率化）
        db.add_all(db_chunks)
        db.flush()  # 全レコードの UUID 採番を確定

        # 各インスタンスを refresh して DB の最新状態を反映
        for db_chunk in db_chunks:
            db.refresh(db_chunk)

        return db_chunks

    # -------------------------------------------------------------------
    # 取得メソッド
    # -------------------------------------------------------------------

    @staticmethod
    def get_by_document_id(
        db: Session,
        document_id: UUID,
    ) -> list[DocumentChunk]:
        """
        特定の文書に紐づく全チャンクを取得する

        文書IDに対応する全チャンクを chunk_index の昇順で返します。
        これにより、文書の元の順序を再現してテキストを結合したり、
        特定の位置のチャンクを参照することが可能になります。

        Args:
            db: SQLAlchemy データベースセッション
            document_id: 対象文書のID（UUID）

        Returns:
            DocumentChunk モデルインスタンスのリスト（chunk_index 昇順）
            チャンクが存在しない場合は空リスト
        """
        stmt = (
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index.asc())  # チャンク順序の昇順
        )
        return list(db.execute(stmt).scalars().all())

    # -------------------------------------------------------------------
    # 削除メソッド
    # -------------------------------------------------------------------

    @staticmethod
    def delete_by_document_id(
        db: Session,
        document_id: UUID,
    ) -> int:
        """
        特定の文書に紐づく全チャンクを削除する

        文書の再処理（テキスト再抽出・再分割）時に、既存のチャンクを
        すべて削除してから新しいチャンクを登録する際に使用します。

        Args:
            db: SQLAlchemy データベースセッション
            document_id: 対象文書のID（UUID）

        Returns:
            削除されたレコード数（int）
        """
        # SQLAlchemy 2.x の delete() を使用してバルク削除
        stmt = delete(DocumentChunk).where(
            DocumentChunk.document_id == document_id
        )
        result = db.execute(stmt)
        db.flush()  # 削除を即座に反映（コミットは呼び出し元に委譲）
        return result.rowcount  # 削除された行数を返却
