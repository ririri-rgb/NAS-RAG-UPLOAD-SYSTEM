# -*- coding: utf-8 -*-
"""
embedding_service.py - ベクトル埋め込み生成サービス

AI設計書 §3「モデル選定」に準拠:
- Embedding: BAAI/bge-m3（ベクトル次元: 1024）

AI設計書 §9「保存先推薦アルゴリズム」Step1 に準拠:
- 各チャンクのEmbeddingを生成
- 平均ベクトル (Mean Pooling) を算出し document_embeddings へ保存

技術要件:
- SentenceTransformers ライブラリで bge-m3 モデルを読み込む
- GPU対応（利用可能時に自動使用）
- 遅延初期化パターンによるメモリ効率化

制約:
- LLM呼び出しは行わない（Phase2-3で実装）
- Ollama呼び出しは行わない
"""

import logging
from typing import List

import numpy as np

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------
# SentenceTransformers のインポートと利用可否フラグ
# ---------------------------------------------------------------
try:
    from sentence_transformers import SentenceTransformer
    _SENTENCE_TRANSFORMERS_AVAILABLE = True
except ImportError:
    _SENTENCE_TRANSFORMERS_AVAILABLE = False
    logger.warning(
        "sentence-transformers がインストールされていません。"
        "Embedding生成は利用できません。"
    )


class EmbeddingService:
    """
    BAAI/bge-m3 モデルを用いたテキストベクトル化サービス。

    主な責務:
    - テキスト（チャンク）を1024次元のベクトルに変換
    - 複数チャンクベクトルの Mean Pooling（平均ベクトル算出）
    - モデルの遅延初期化（初回呼び出し時にロード）

    AI設計書 §3:
    「Embedding: BAAI/bge-m3（ベクトル次元: 1024）」

    制約:
    - LLM利用禁止（Embedding生成のみ）
    - Ollama呼び出し禁止
    """

    # AI設計書 §3 に準拠するモデル名
    MODEL_NAME = "BAAI/bge-m3"

    # AI設計書 §3 に準拠する出力次元数
    EMBEDDING_DIM = 1024

    def __init__(self, model_name: str | None = None, device: str | None = None):
        """
        EmbeddingServiceの初期化。

        Args:
            model_name: 使用するモデル名（省略時は BAAI/bge-m3）
            device: 推論デバイス（"cuda", "cpu" 等、省略時は自動選択）
        """
        self._model_name = model_name or self.MODEL_NAME
        self._device = device
        # SentenceTransformer の遅延初期化用
        self._model: "SentenceTransformer | None" = None

    def _get_model(self) -> "SentenceTransformer":
        """
        SentenceTransformer モデルを遅延初期化して返す。

        bge-m3 モデルは約1.7GBのサイズがあるため、
        初回呼び出し時にのみロードし、以降はキャッシュを再利用する。

        Returns:
            初期化済みの SentenceTransformer モデル

        Raises:
            RuntimeError: sentence-transformers がインストールされていない場合
        """
        if not _SENTENCE_TRANSFORMERS_AVAILABLE:
            raise RuntimeError(
                "sentence-transformers がインストールされていません。"
                "pip install sentence-transformers でインストールしてください。"
            )

        if self._model is None:
            logger.info(
                f"Embedding モデルを読み込み中: {self._model_name} "
                f"(device={self._device or 'auto'})"
            )
            kwargs = {}
            if self._device:
                kwargs["device"] = self._device
            self._model = SentenceTransformer(self._model_name, **kwargs)
            logger.info(
                f"Embedding モデルの読み込み完了: {self._model_name}, "
                f"dim={self._model.get_sentence_embedding_dimension()}"
            )

        return self._model

    def encode(self, texts: List[str], batch_size: int = 32) -> np.ndarray:
        """
        テキストリストをベクトルに変換する。

        Args:
            texts: ベクトル化対象のテキストリスト
            batch_size: バッチサイズ（メモリ効率のため調整可能）

        Returns:
            np.ndarray: (N, 1024) のベクトル配列

        Raises:
            RuntimeError: モデルが利用できない場合
            ValueError: 空のテキストリストが渡された場合
        """
        if not texts:
            raise ValueError("ベクトル化対象のテキストリストが空です。")

        model = self._get_model()

        logger.info(
            f"Embedding 生成開始: テキスト数={len(texts)}, "
            f"batch_size={batch_size}"
        )

        # SentenceTransformer.encode() はnp.ndarrayを返す
        embeddings = model.encode(
            texts,
            batch_size=batch_size,
            show_progress_bar=False,
            normalize_embeddings=True,  # コサイン類似度用に正規化
        )

        logger.info(
            f"Embedding 生成完了: shape={embeddings.shape}"
        )

        return embeddings

    def encode_single(self, text: str) -> np.ndarray:
        """
        単一テキストをベクトルに変換する。

        クエリ文字列のベクトル化などに使用。

        Args:
            text: ベクトル化対象のテキスト

        Returns:
            np.ndarray: (1024,) の1次元ベクトル
        """
        embeddings = self.encode([text])
        return embeddings[0]

    def mean_pooling(self, embeddings: np.ndarray) -> np.ndarray:
        """
        複数のベクトルから平均ベクトル（Mean Pooling）を算出する。

        AI設計書 §9 Step1:
        「document_chunks の各チャンクで計算された Embedding の
         平均ベクトル (Mean Pooling) を document_embeddings として保存」

        Args:
            embeddings: (N, 1024) のベクトル配列

        Returns:
            np.ndarray: (1024,) の平均ベクトル（L2正規化済み）

        Raises:
            ValueError: 空のベクトル配列が渡された場合
        """
        if embeddings.size == 0:
            raise ValueError("Mean Pooling の入力ベクトルが空です。")

        # 各次元について平均を算出
        mean_vector = np.mean(embeddings, axis=0)

        # L2正規化（コサイン類似度計算の精度向上のため）
        norm = np.linalg.norm(mean_vector)
        if norm > 0:
            mean_vector = mean_vector / norm

        logger.info(
            f"Mean Pooling 完了: "
            f"入力チャンク数={embeddings.shape[0]}, "
            f"出力次元数={mean_vector.shape[0]}"
        )

        return mean_vector
