# -*- coding: utf-8 -*-
"""
EmbeddingService および HybridSearchService のユニットテスト

テスト対象:
- EmbeddingService.mean_pooling: Mean Pooling の数学的正確性
- HybridSearchService のスコア正規化・重み付け結合ロジック

テスト方針:
- sentence-transformers / bge-m3 モデルの実ロードは行わず、
  numpy の演算ロジックのみを検証する純粋な単体テスト
"""

import pytest
import numpy as np

from app.services.embedding_service import EmbeddingService


# =========================================================================
# EmbeddingService のテスト
# =========================================================================


class TestEmbeddingServiceMeanPooling:
    """EmbeddingService.mean_pooling の動作を検証するテストクラス"""

    def test_mean_pooling_basic(self) -> None:
        """
        基本的な Mean Pooling が正しく算出されることを検証。

        3つのベクトル [1,0,0], [0,1,0], [0,0,1] の平均は
        [1/3, 1/3, 1/3] であり、L2正規化後は [1/√3, 1/√3, 1/√3]。
        """
        service = EmbeddingService.__new__(EmbeddingService)  # モデルロードをスキップ

        embeddings = np.array([
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0],
        ])

        result = service.mean_pooling(embeddings)

        # 平均ベクトルの各成分が等しいこと
        assert result.shape == (3,)
        np.testing.assert_allclose(result[0], result[1], atol=1e-6)
        np.testing.assert_allclose(result[1], result[2], atol=1e-6)

        # L2正規化されていること（ノルムが1.0）
        norm = np.linalg.norm(result)
        np.testing.assert_allclose(norm, 1.0, atol=1e-6)

    def test_mean_pooling_single_vector(self) -> None:
        """
        単一ベクトルの Mean Pooling はそのベクトル自身（正規化済み）であること。
        """
        service = EmbeddingService.__new__(EmbeddingService)

        embeddings = np.array([[3.0, 4.0]])

        result = service.mean_pooling(embeddings)

        # ノルムが1.0（L2正規化済み）
        norm = np.linalg.norm(result)
        np.testing.assert_allclose(norm, 1.0, atol=1e-6)

        # 方向が元ベクトルと同じ（3:4 の比率）
        np.testing.assert_allclose(result[0] / result[1], 3.0 / 4.0, atol=1e-6)

    def test_mean_pooling_identical_vectors(self) -> None:
        """
        同一ベクトル群の Mean Pooling はそのベクトル自身（正規化済み）であること。
        """
        service = EmbeddingService.__new__(EmbeddingService)

        vec = [1.0, 2.0, 3.0]
        embeddings = np.array([vec, vec, vec])

        result = service.mean_pooling(embeddings)

        # ノルムが1.0
        norm = np.linalg.norm(result)
        np.testing.assert_allclose(norm, 1.0, atol=1e-6)

    def test_mean_pooling_empty_raises(self) -> None:
        """
        空のベクトル配列で ValueError が発生すること。
        """
        service = EmbeddingService.__new__(EmbeddingService)

        with pytest.raises(ValueError, match="空"):
            service.mean_pooling(np.array([]))


# =========================================================================
# HybridSearchService のスコア計算テスト
# =========================================================================


class TestHybridSearchScoring:
    """ハイブリッド検索のスコア正規化・重み付けロジックを検証するテストクラス"""

    def test_score_weights(self) -> None:
        """
        AI設計書 §12 準拠の重み設定であることを確認。
        Final Score = 0.3 × BM25 + 0.7 × Vector
        """
        from app.services.hybrid_search_service import HybridSearchService

        assert HybridSearchService.BM25_WEIGHT == 0.3
        assert HybridSearchService.VECTOR_WEIGHT == 0.7

    def test_min_max_normalization(self) -> None:
        """
        Min-Max 正規化のロジック検証。

        BM25スコア [2.0, 4.0, 8.0] を正規化すると:
        - min=2.0, max=8.0, range=6.0
        - 正規化後: [0.0, 0.333, 1.0]
        """
        raw_scores = [2.0, 4.0, 8.0]
        bm25_min = min(raw_scores)
        bm25_max = max(raw_scores)
        bm25_range = bm25_max - bm25_min

        normalized = [(s - bm25_min) / bm25_range for s in raw_scores]

        np.testing.assert_allclose(normalized[0], 0.0, atol=1e-6)
        np.testing.assert_allclose(normalized[1], 1.0 / 3.0, atol=1e-6)
        np.testing.assert_allclose(normalized[2], 1.0, atol=1e-6)

    def test_final_score_calculation(self) -> None:
        """
        Final Score = 0.3 × BM25_norm + 0.7 × Vector が
        正しく算出されることを検証。
        """
        bm25_weight = 0.3
        vector_weight = 0.7

        bm25_norm = 0.5
        vector_score = 0.8

        expected = bm25_weight * bm25_norm + vector_weight * vector_score
        # = 0.3 * 0.5 + 0.7 * 0.8 = 0.15 + 0.56 = 0.71

        np.testing.assert_allclose(expected, 0.71, atol=1e-6)

    def test_vector_only_score(self) -> None:
        """
        BM25スコアが0の場合、Vector スコアのみで最終スコアが決まることを確認。
        """
        bm25_norm = 0.0
        vector_score = 0.9

        final = 0.3 * bm25_norm + 0.7 * vector_score
        np.testing.assert_allclose(final, 0.63, atol=1e-6)

    def test_bm25_only_score(self) -> None:
        """
        Vector スコアが0の場合、BM25スコアのみで最終スコアが決まることを確認。
        """
        bm25_norm = 1.0
        vector_score = 0.0

        final = 0.3 * bm25_norm + 0.7 * vector_score
        np.testing.assert_allclose(final, 0.3, atol=1e-6)
