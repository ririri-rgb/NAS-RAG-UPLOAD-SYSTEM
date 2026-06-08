# -*- coding: utf-8 -*-
"""
hybrid_search_service.py - ハイブリッド検索サービス

AI設計書 §12「ハイブリッド検索設計」に準拠:
- 検索方式: BM25 + Vector Search
- Final Score = 0.3 × BM25 + 0.7 × Vector

BM25 はPostgreSQLの Full Text Search (ts_rank) で近似実装する。
Vector Search は pgvector のコサイン類似度を使用する。
両スコアを Min-Max 正規化して重み付け結合する。

制約:
- LLM利用禁止
- Ollama呼び出し禁止
"""

import logging
from dataclasses import dataclass
from typing import List, Tuple
from uuid import UUID

from sqlalchemy import select, func, text, cast, String
from sqlalchemy.orm import Session

from app.models.chunk import DocumentChunk
from app.models.document import Document
from app.repositories.vector_repository import VectorRepository
from app.services.embedding_service import EmbeddingService

logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    """
    ハイブリッド検索の結果を格納するデータクラス。

    Attributes:
        chunk_id: チャンクID
        document_id: 所属する文書のID
        chunk_index: 文書内のチャンク順序番号
        content: チャンクテキスト
        vector_score: ベクトル類似度スコア（0.0〜1.0）
        bm25_score: BM25スコア（正規化後: 0.0〜1.0）
        final_score: 最終スコア（0.3 × BM25 + 0.7 × Vector）
    """
    chunk_id: UUID
    document_id: UUID
    chunk_index: int
    content: str
    vector_score: float
    bm25_score: float
    final_score: float


class HybridSearchService:
    """
    BM25 + Vector Search によるハイブリッド検索サービス。

    AI設計書 §12:
    「検索方式: BM25 + Vector Search
     Final Score = 0.3 × BM25 + 0.7 × Vector」

    BM25 は PostgreSQL の Full Text Search（ts_rank / ts_rank_cd）で
    近似実装する。日本語テキストの検索には pg_trgm の trigram 類似度を
    フォールバックとして使用する。

    処理フロー:
    1. クエリテキストをベクトル化
    2. Vector検索: コサイン類似度で上位候補を取得
    3. BM25検索: テキスト一致度で上位候補を取得
    4. スコア正規化（Min-Max Normalization）
    5. 重み付け結合（0.3 × BM25_norm + 0.7 × Vector）
    6. 最終スコア降順で Top K 件を返却

    制約:
    - LLM利用禁止
    - Ollama呼び出し禁止
    """

    # AI設計書 §12 準拠の重み設定
    BM25_WEIGHT = 0.3
    VECTOR_WEIGHT = 0.7

    def __init__(self):
        """HybridSearchService の初期化。"""
        self._embedding_service = EmbeddingService()
        self._vector_repo = VectorRepository()

    def search(
        self,
        db: Session,
        query: str,
        top_k: int = 20,
        vector_threshold: float = 0.0,
    ) -> list[SearchResult]:
        """
        ハイブリッド検索を実行する。

        AI設計書 §12:
        「Final Score = 0.3 × BM25 + 0.7 × Vector」

        Args:
            db: SQLAlchemy データベースセッション
            query: 検索クエリ文字列
            top_k: 取得件数上限（デフォルト: 20）
            vector_threshold: ベクトル検索の類似度下限閾値

        Returns:
            SearchResult のリスト（final_score 降順）
        """
        logger.info(f"ハイブリッド検索開始: query='{query[:50]}...', top_k={top_k}")

        # -------------------------------------------------------
        # Step 1: クエリベクトル生成
        # -------------------------------------------------------
        query_vector = self._embedding_service.encode_single(query)

        # -------------------------------------------------------
        # Step 2: Vector検索（コサイン類似度）
        # -------------------------------------------------------
        vector_results = self._vector_repo.search_similar_chunks(
            db=db,
            query_embedding=query_vector.tolist(),
            top_k=top_k * 2,  # BM25との重複を考慮して多めに取得
            threshold=vector_threshold,
        )

        # chunk_id をキーとした辞書に変換
        vector_scores: dict[UUID, Tuple[DocumentChunk, float]] = {}
        for chunk, score in vector_results:
            vector_scores[chunk.id] = (chunk, score)

        # -------------------------------------------------------
        # Step 3: BM25検索（PostgreSQL trigram 類似度）
        # -------------------------------------------------------
        bm25_results = self._bm25_search(db=db, query=query, top_k=top_k * 2)

        # chunk_id をキーとした辞書に変換
        bm25_scores: dict[UUID, Tuple[DocumentChunk, float]] = {}
        for chunk, score in bm25_results:
            bm25_scores[chunk.id] = (chunk, score)

        # -------------------------------------------------------
        # Step 4: 結果の統合（Union）
        # -------------------------------------------------------
        all_chunk_ids = set(vector_scores.keys()) | set(bm25_scores.keys())

        if not all_chunk_ids:
            logger.info("検索結果が0件です。")
            return []

        # -------------------------------------------------------
        # Step 5: スコア正規化（Min-Max Normalization）
        # -------------------------------------------------------
        # Vector スコアは既に 0〜1 の範囲だが、BM25 スコアは上限がないため正規化
        raw_bm25 = [score for _, score in bm25_scores.values()] if bm25_scores else [0.0]
        bm25_min = min(raw_bm25)
        bm25_max = max(raw_bm25)
        bm25_range = bm25_max - bm25_min if bm25_max > bm25_min else 1.0

        # -------------------------------------------------------
        # Step 6: 重み付け結合
        # -------------------------------------------------------
        merged_results: list[SearchResult] = []

        for chunk_id in all_chunk_ids:
            # Vector スコア取得（存在しなければ 0.0）
            if chunk_id in vector_scores:
                chunk, v_score = vector_scores[chunk_id]
            else:
                v_score = 0.0

            # BM25 スコア取得・正規化（存在しなければ 0.0）
            if chunk_id in bm25_scores:
                _, raw_b_score = bm25_scores[chunk_id]
                b_score_norm = (raw_b_score - bm25_min) / bm25_range
            else:
                b_score_norm = 0.0

            # チャンク情報取得（Vector結果とBM25結果のいずれかから取得）
            if chunk_id in vector_scores:
                chunk = vector_scores[chunk_id][0]
            else:
                chunk = bm25_scores[chunk_id][0]

            # 最終スコア算出: 0.3 × BM25 + 0.7 × Vector
            final_score = (
                self.BM25_WEIGHT * b_score_norm +
                self.VECTOR_WEIGHT * v_score
            )

            merged_results.append(SearchResult(
                chunk_id=chunk.id,
                document_id=chunk.document_id,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                vector_score=v_score,
                bm25_score=b_score_norm,
                final_score=final_score,
            ))

        # -------------------------------------------------------
        # Step 7: 最終スコア降順でソートし Top K 件を返却
        # -------------------------------------------------------
        merged_results.sort(key=lambda r: r.final_score, reverse=True)
        final_results = merged_results[:top_k]

        logger.info(
            f"ハイブリッド検索完了: "
            f"Vector候補={len(vector_scores)}, "
            f"BM25候補={len(bm25_scores)}, "
            f"統合結果={len(final_results)}"
        )

        return final_results

    def _bm25_search(
        self,
        db: Session,
        query: str,
        top_k: int = 40,
    ) -> List[Tuple[DocumentChunk, float]]:
        """
        PostgreSQL の trigram 類似度を用いた BM25 近似のキーワード検索。

        pg_trgm 拡張の similarity() 関数、または LIKE 演算子をフォールバックとして
        日本語テキストの全文検索を行う。

        trigram (3文字のN-gram) ベースの類似度は、
        日本語の形態素解析が不要で、部分一致検索にも対応できる。

        Args:
            db: SQLAlchemy データベースセッション
            query: 検索クエリ文字列
            top_k: 取得件数上限

        Returns:
            (DocumentChunk, bm25_score) のタプルリスト
        """
        if not query or not query.strip():
            return []

        # -----------------------------------------------------------
        # pg_trgm 拡張の similarity() を使用したトライグラム類似度検索
        # -----------------------------------------------------------
        # pg_trgm が利用できない場合は LIKE ベースのフォールバックを使用
        try:
            # pg_trgm の similarity() 関数を使用
            similarity_func = func.similarity(
                DocumentChunk.content, query
            ).label("bm25_score")

            stmt = (
                select(DocumentChunk, similarity_func)
                .join(Document, Document.document_id == DocumentChunk.document_id)
                .where(DocumentChunk.content.isnot(None))
                .where(Document.deleted_at.is_(None))
                .where(similarity_func > 0.0)
                .order_by(similarity_func.desc())
                .limit(top_k)
            )

            results = db.execute(stmt).all()
            return [
                (chunk, float(score))
                for chunk, score in results
            ]

        except Exception as e:
            logger.warning(
                f"pg_trgm 検索に失敗。LIKE フォールバックを使用: {e}"
            )
            return self._bm25_search_fallback(db=db, query=query, top_k=top_k)

    def _bm25_search_fallback(
        self,
        db: Session,
        query: str,
        top_k: int = 40,
    ) -> List[Tuple[DocumentChunk, float]]:
        """
        pg_trgm が利用できない場合の LIKE ベースフォールバック検索。

        クエリをスペースで分割し、各トークンの LIKE 部分一致で
        マッチしたチャンクをスコアリングする。

        Args:
            db: SQLAlchemy データベースセッション
            query: 検索クエリ文字列
            top_k: 取得件数上限

        Returns:
            (DocumentChunk, score) のタプルリスト
        """
        # クエリをトークン分割
        tokens = query.strip().split()
        if not tokens:
            return []

        # 各トークンについて LIKE 検索
        # マッチしたトークン数 / 全トークン数 をスコアとする
        stmt = (
            select(DocumentChunk)
            .join(Document, Document.document_id == DocumentChunk.document_id)
            .where(DocumentChunk.content.isnot(None))
            .where(Document.deleted_at.is_(None))
        )
        all_chunks = list(db.execute(stmt).scalars().all())

        scored_results: list[Tuple[DocumentChunk, float]] = []
        for chunk in all_chunks:
            if not chunk.content:
                continue
            content_lower = chunk.content.lower()
            matched = sum(1 for token in tokens if token.lower() in content_lower)
            if matched > 0:
                score = matched / len(tokens)
                scored_results.append((chunk, score))

        # スコア降順でソート
        scored_results.sort(key=lambda x: x[1], reverse=True)

        return scored_results[:top_k]
