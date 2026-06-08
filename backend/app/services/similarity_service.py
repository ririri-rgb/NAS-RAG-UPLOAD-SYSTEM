# -*- coding: utf-8 -*-
"""
similarity_service.py - 類似文書検索サービス

AI設計書 §11「類似文書検索設計」に準拠:
- 検索対象: document_embeddings
- 検索方式: Cosine Similarity
- 上位: Top10
- 閾値: 0.85 以上

AI設計書 §9「保存先推薦アルゴリズム」に準拠:
- Step1: 文書 Embedding 生成（Mean Pooling）
- Step2: 類似文書検索（Vector Search）
- Step3: 保存先集計
- Step4: スコアリング（Final Score = 類似度平均 × 出現頻度）
- Step5: ランキング（Top3採用）

制約:
- LLM利用禁止（推薦理由の生成は Phase2-3 で実装）
- Ollama呼び出し禁止
"""

import logging
from dataclasses import dataclass, field
from typing import List, Tuple
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.document_embedding import DocumentEmbedding
from app.repositories.document_repository import DocumentRepository
from app.repositories.vector_repository import VectorRepository
from app.services.embedding_service import EmbeddingService

logger = logging.getLogger(__name__)


@dataclass
class SimilarDocument:
    """
    類似文書の検索結果を格納するデータクラス。

    Attributes:
        document_id: 文書ID
        file_name: ファイル名
        folder_path: NAS上のフォルダパス（None可）
        similarity_score: コサイン類似度スコア (0.0〜1.0)
    """
    document_id: UUID
    file_name: str
    folder_path: str | None
    similarity_score: float


@dataclass
class FolderRecommendation:
    """
    保存先フォルダの推薦結果を格納するデータクラス。

    AI設計書 §9 Step4:
    「Final Score = 類似度平均 × 出現頻度」

    Attributes:
        folder_path: 推薦フォルダパス
        score: 最終スコア（類似度平均 × 出現頻度）
        frequency: このフォルダに保存された類似文書の数
        avg_similarity: 類似度の平均値
    """
    folder_path: str
    score: float
    frequency: int
    avg_similarity: float


class SimilarityService:
    """
    類似文書検索と保存先推薦を行うサービスクラス。

    主な責務:
    - テキストまたはベクトルによる類似文書の検索
    - 検索結果に基づく保存先フォルダの推薦（スコアリング・ランキング）
    - 検索履歴の記録

    制約:
    - LLM利用禁止（推薦理由生成は Phase2-3 で実装）
    - Ollama呼び出し禁止
    """

    # AI設計書 §11 準拠パラメータ
    DEFAULT_TOP_K = 10
    DEFAULT_THRESHOLD = 0.85
    # AI設計書 §9 Step5 準拠: 推薦フォルダ数
    FOLDER_RECOMMENDATION_TOP_K = 3

    def __init__(self):
        """SimilarityService の初期化。"""
        self._embedding_service = EmbeddingService()
        self._vector_repo = VectorRepository()
        self._doc_repo = DocumentRepository()

    def find_similar_documents(
        self,
        db: Session,
        query_text: str,
        top_k: int | None = None,
        threshold: float | None = None,
    ) -> list[SimilarDocument]:
        """
        テキストから類似文書を検索する。

        AI設計書 §11:
        「検索方式: Cosine Similarity, 上位: Top10, 閾値: 0.85 以上」

        処理フロー:
        1. クエリテキストをベクトル化
        2. document_embeddings とのコサイン類似度検索
        3. 閾値以上の結果をスコア降順で返却

        Args:
            db: SQLAlchemy データベースセッション
            query_text: 検索クエリテキスト
            top_k: 取得件数上限（デフォルト: 10）
            threshold: 類似度の下限閾値（デフォルト: 0.85）

        Returns:
            SimilarDocument のリスト（スコア降順）
        """
        _top_k = top_k or self.DEFAULT_TOP_K
        _threshold = threshold if threshold is not None else self.DEFAULT_THRESHOLD

        # Step 1: クエリテキストをベクトル化
        query_vector = self._embedding_service.encode_single(query_text)

        # Step 2: document_embeddings でベクトル検索
        results = self._vector_repo.search_similar_documents(
            db=db,
            query_embedding=query_vector.tolist(),
            top_k=_top_k,
            threshold=_threshold,
        )

        # Step 3: 結果を SimilarDocument に変換
        similar_docs: list[SimilarDocument] = []
        for doc_emb, score in results:
            doc = self._doc_repo.get_by_id(db=db, document_id=doc_emb.document_id)
            if doc:
                similar_docs.append(SimilarDocument(
                    document_id=doc.document_id,
                    file_name=doc.file_name,
                    folder_path=doc.folder_path,
                    similarity_score=score,
                ))

        logger.info(
            f"類似文書検索完了: "
            f"クエリ長={len(query_text)}, "
            f"結果数={len(similar_docs)}, "
            f"top_k={_top_k}, threshold={_threshold}"
        )

        return similar_docs

    def find_similar_by_document_id(
        self,
        db: Session,
        document_id: UUID,
        top_k: int | None = None,
        threshold: float | None = None,
    ) -> list[SimilarDocument]:
        """
        既存文書IDから類似文書を検索する。

        対象文書の document_embedding を取得し、
        それをクエリベクトルとして類似度検索を実行する。

        Args:
            db: SQLAlchemy データベースセッション
            document_id: 検索元文書のID
            top_k: 取得件数上限
            threshold: 類似度の下限閾値

        Returns:
            SimilarDocument のリスト（検索元文書自体は除外）
        """
        _top_k = top_k or self.DEFAULT_TOP_K
        _threshold = threshold if threshold is not None else self.DEFAULT_THRESHOLD

        # 検索元文書のベクトルを取得
        from sqlalchemy import select
        stmt = select(DocumentEmbedding).where(
            DocumentEmbedding.document_id == document_id
        )
        doc_emb = db.execute(stmt).scalars().first()
        if doc_emb is None:
            logger.warning(
                f"文書ベクトルが見つかりません: document_id={document_id}"
            )
            return []

        # ベクトル検索（自身を除外するため top_k + 1 で検索）
        results = self._vector_repo.search_similar_documents(
            db=db,
            query_embedding=list(doc_emb.embedding),
            top_k=_top_k + 1,
            threshold=_threshold,
        )

        # 検索元文書自体を結果から除外
        similar_docs: list[SimilarDocument] = []
        for result_emb, score in results:
            if result_emb.document_id == document_id:
                continue  # 自身を除外
            doc = self._doc_repo.get_by_id(db=db, document_id=result_emb.document_id)
            if doc:
                similar_docs.append(SimilarDocument(
                    document_id=doc.document_id,
                    file_name=doc.file_name,
                    folder_path=doc.folder_path,
                    similarity_score=score,
                ))

        return similar_docs[:_top_k]

    def recommend_folders(
        self,
        db: Session,
        document_id: UUID,
        top_k: int | None = None,
    ) -> list[FolderRecommendation]:
        """
        類似文書の保存先に基づいてフォルダを推薦する。

        AI設計書 §9「保存先推薦アルゴリズム」:
        - Step2: 類似文書検索
        - Step3: 保存先集計
        - Step4: Final Score = 類似度平均 × 出現頻度
        - Step5: ランキング（Top3採用）

        Args:
            db: SQLAlchemy データベースセッション
            document_id: 推薦対象の文書ID
            top_k: 推薦フォルダ数（デフォルト: 3）

        Returns:
            FolderRecommendation のリスト（スコア降順）
        """
        _top_k = top_k or self.FOLDER_RECOMMENDATION_TOP_K

        # Step 2: 類似文書検索
        similar_docs = self.find_similar_by_document_id(db=db, document_id=document_id)

        if not similar_docs:
            logger.info(f"類似文書なし。フォルダ推薦をスキップ: document_id={document_id}")
            return []

        # Step 3: 保存先集計（folder_pathごとに類似度スコアを集約）
        folder_scores: dict[str, list[float]] = {}
        for doc in similar_docs:
            if doc.folder_path:
                folder_scores.setdefault(doc.folder_path, []).append(doc.similarity_score)

        if not folder_scores:
            logger.info("類似文書にフォルダパスが設定されていません。")
            return []

        # Step 4: スコアリング（Final Score = 類似度平均 × 出現頻度）
        recommendations: list[FolderRecommendation] = []
        for folder_path, scores in folder_scores.items():
            frequency = len(scores)
            avg_similarity = sum(scores) / frequency
            final_score = avg_similarity * frequency
            recommendations.append(FolderRecommendation(
                folder_path=folder_path,
                score=final_score,
                frequency=frequency,
                avg_similarity=avg_similarity,
            ))

        # Step 5: ランキング（スコア降順でTop K）
        recommendations.sort(key=lambda r: r.score, reverse=True)

        logger.info(
            f"フォルダ推薦完了: document_id={document_id}, "
            f"推薦数={min(len(recommendations), _top_k)}"
        )

        return recommendations[:_top_k]
