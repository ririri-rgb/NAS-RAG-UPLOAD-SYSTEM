# -*- coding: utf-8 -*-
"""
vector_repository.py - ベクトルデータリポジトリ

document_chunks.embedding および document_embeddings テーブルに対する
ベクトル操作を提供するリポジトリ。

pgvector の cosine distance 演算子 (`<=>`) を使用した
ベクトル類似度検索を実装する。

AI設計書 §11 類似文書検索設計:
- 検索対象: document_embeddings
- 検索方式: Cosine Similarity
- 上位: Top10
- 閾値: 0.85 以上

制約:
- LLM利用禁止
- Ollama呼び出し禁止
"""

from uuid import UUID
from typing import List, Tuple

from sqlalchemy import select, delete, text
from sqlalchemy.orm import Session

from app.models.chunk import DocumentChunk
from app.models.document import Document
from app.models.document_embedding import DocumentEmbedding


class VectorRepository:
    """
    ベクトルデータのCRUDおよび類似度検索を提供するリポジトリクラス。

    主な責務:
    - チャンクベクトルの一括更新（Phase2-1で作成されたチャンクにembeddingを付与）
    - 文書ベクトル（Mean Pooling結果）の保存
    - pgvector を用いたコサイン類似度検索（チャンクレベル / 文書レベル）
    """

    # ---------------------------------------------------------------
    # チャンクベクトル操作
    # ---------------------------------------------------------------

    @staticmethod
    def update_chunk_embeddings(
        db: Session,
        chunk_ids: list[UUID],
        embeddings: list[list[float]],
    ) -> int:
        """
        チャンクレコード群にベクトル埋め込みを一括更新する。

        Phase2-1 で作成された document_chunks レコードの
        embedding カラム（初期値 NULL）を更新する。

        Args:
            db: SQLAlchemy データベースセッション
            chunk_ids: 更新対象のチャンクIDリスト
            embeddings: 対応するベクトルのリスト（各要素は1024次元float配列）

        Returns:
            更新されたレコード数

        Raises:
            ValueError: chunk_ids と embeddings の長さが一致しない場合
        """
        if len(chunk_ids) != len(embeddings):
            raise ValueError(
                f"chunk_ids ({len(chunk_ids)}) と "
                f"embeddings ({len(embeddings)}) の長さが一致しません。"
            )

        updated = 0
        for chunk_id, embedding in zip(chunk_ids, embeddings):
            stmt = (
                select(DocumentChunk)
                .where(DocumentChunk.id == chunk_id)
            )
            chunk = db.execute(stmt).scalars().first()
            if chunk:
                chunk.embedding = embedding
                updated += 1

        db.flush()
        return updated

    # ---------------------------------------------------------------
    # 文書ベクトル操作
    # ---------------------------------------------------------------

    @staticmethod
    def upsert_document_embedding(
        db: Session,
        document_id: UUID,
        embedding: list[float],
    ) -> DocumentEmbedding:
        """
        文書のMean Poolingベクトルを保存（存在すれば更新）する。

        AI設計書 §9 Step1:
        「各チャンクで計算された Embedding の平均ベクトル (Mean Pooling) を
         document_embeddings として保存」

        Args:
            db: SQLAlchemy データベースセッション
            document_id: 対象文書のID
            embedding: 平均ベクトル（1024次元float配列）

        Returns:
            保存された DocumentEmbedding インスタンス
        """
        # 既存レコードを検索
        stmt = select(DocumentEmbedding).where(
            DocumentEmbedding.document_id == document_id
        )
        existing = db.execute(stmt).scalars().first()

        if existing:
            # 既存レコードの更新（再解析時の冪等性確保）
            existing.embedding = embedding
            db.flush()
            db.refresh(existing)
            return existing
        else:
            # 新規レコードの作成
            doc_emb = DocumentEmbedding(
                document_id=document_id,
                embedding=embedding,
            )
            db.add(doc_emb)
            db.flush()
            db.refresh(doc_emb)
            return doc_emb

    @staticmethod
    def delete_document_embedding(
        db: Session,
        document_id: UUID,
    ) -> int:
        """
        文書のベクトルレコードを削除する。

        Args:
            db: SQLAlchemy データベースセッション
            document_id: 対象文書のID

        Returns:
            削除されたレコード数
        """
        stmt = delete(DocumentEmbedding).where(
            DocumentEmbedding.document_id == document_id
        )
        result = db.execute(stmt)
        db.flush()
        return result.rowcount

    # ---------------------------------------------------------------
    # ベクトル類似度検索
    # ---------------------------------------------------------------

    @staticmethod
    def search_similar_chunks(
        db: Session,
        query_embedding: list[float],
        top_k: int = 20,
        threshold: float = 0.0,
    ) -> List[Tuple[DocumentChunk, float]]:
        """
        チャンクレベルのベクトル類似度検索を行う。

        RAG検索 (AI設計書 §14) で使用:
        「質問 -> Embedding -> chunk_embeddings 検索 -> Top20取得」

        pgvector の cosine distance 演算子 `<=>` を使用し、
        コサイン類似度 = 1 - cosine_distance で算出する。

        Args:
            db: SQLAlchemy データベースセッション
            query_embedding: クエリベクトル（1024次元）
            top_k: 取得件数上限（デフォルト: 20, RAG用）
            threshold: 類似度の下限閾値（0.0〜1.0）

        Returns:
            (DocumentChunk, similarity_score) のタプルリスト（スコア降順）
        """
        # pgvector の cosine_distance は「1 - cosine_similarity」を返す
        # したがって similarity = 1 - cosine_distance
        similarity_expr = (
            1 - DocumentChunk.embedding.cosine_distance(query_embedding)
        ).label("similarity")

        stmt = (
            select(DocumentChunk, similarity_expr)
            .join(Document, Document.document_id == DocumentChunk.document_id)
            .where(DocumentChunk.embedding.isnot(None))  # embedding未設定のチャンクを除外
            .where(Document.deleted_at.is_(None))
            .order_by(similarity_expr.desc())
            .limit(top_k)
        )

        results = db.execute(stmt).all()

        # 閾値フィルタリング
        filtered = [
            (chunk, float(score))
            for chunk, score in results
            if float(score) >= threshold
        ]

        return filtered

    @staticmethod
    def search_similar_documents(
        db: Session,
        query_embedding: list[float],
        top_k: int = 10,
        threshold: float = 0.85,
    ) -> List[Tuple[DocumentEmbedding, float]]:
        """
        文書レベルのベクトル類似度検索を行う。

        AI設計書 §11 類似文書検索設計:
        - 検索対象: document_embeddings
        - 検索方式: Cosine Similarity
        - 上位: Top10
        - 閾値: 0.85 以上

        Args:
            db: SQLAlchemy データベースセッション
            query_embedding: クエリベクトル（1024次元）
            top_k: 取得件数上限（デフォルト: 10）
            threshold: 類似度の下限閾値（デフォルト: 0.85）

        Returns:
            (DocumentEmbedding, similarity_score) のタプルリスト（スコア降順）
        """
        similarity_expr = (
            1 - DocumentEmbedding.embedding.cosine_distance(query_embedding)
        ).label("similarity")

        stmt = (
            select(DocumentEmbedding, similarity_expr)
            .join(Document, Document.document_id == DocumentEmbedding.document_id)
            .where(similarity_expr >= threshold)
            .where(Document.deleted_at.is_(None))
            .order_by(similarity_expr.desc())
            .limit(top_k)
        )

        results = db.execute(stmt).all()

        return [
            (doc_emb, float(score))
            for doc_emb, score in results
        ]
