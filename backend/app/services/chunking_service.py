"""
chunking_service.py - テキストチャンキングサービス

AI設計書 §6「Chunking 設計」に準拠:
- 目的: RAG検索用
- Chunk サイズ: 500文字
- Overlap: 100文字

正規化済みテキストを固定サイズのチャンクに分割し、
後続の Embedding 生成（Phase2-2）および RAG 検索に
使用可能な文字列リストを生成する。

Overlap を設けることで、チャンク境界で文脈が途切れる
問題を緩和する。
"""

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class ChunkConfig:
    """
    チャンキングの設定パラメータ。

    AI設計書 §6 に基づくデフォルト値:
    - chunk_size: 500文字（LLMのコンテキスト長・処理速度最適化のため）
    - overlap: 100文字

    Attributes:
        chunk_size: 1チャンクあたりの最大文字数
        overlap: 隣接チャンク間の重複文字数
    """
    chunk_size: int = 500
    overlap: int = 100


class ChunkingService:
    """
    テキストをチャンク（断片）に分割するサービスクラス。

    AI設計書 §6「Chunking 設計」の仕様:
    - 目的: RAG 検索用にテキストを適切な単位に分割
    - サイズ: 500文字
    - オーバーラップ: 100文字

    使用箇所:
    - JobManager の文書解析パイプライン内で、
      テキスト抽出・正規化後に呼び出される

    チャンク分割アルゴリズム:
    テキスト全体を先頭から chunk_size 文字ずつスライスし、
    次のチャンクの開始位置を (chunk_size - overlap) 文字進める。
    これにより、隣接するチャンク間に overlap 文字分の重複が生まれ、
    文脈の途切れを緩和する。
    """

    def __init__(self, config: ChunkConfig | None = None):
        """
        チャンキングサービスの初期化。

        Args:
            config: チャンキング設定。省略時はAI設計書準拠のデフォルト値を使用。
        """
        self.config = config or ChunkConfig()

        # バリデーション: overlap は chunk_size 未満でなければならない
        if self.config.overlap >= self.config.chunk_size:
            raise ValueError(
                f"overlap ({self.config.overlap}) は "
                f"chunk_size ({self.config.chunk_size}) 未満である必要があります。"
            )

        logger.info(
            f"ChunkingService 初期化: "
            f"chunk_size={self.config.chunk_size}, "
            f"overlap={self.config.overlap}"
        )

    @staticmethod
    def clean_text(text: str) -> str:
        """
        テキストのクリーニング（正規化）を行う。

        TextNormalizer に処理を委譲する互換メソッド。
        制御文字除去・空白行除去・連続改行圧縮を実施する。

        Args:
            text: クリーニング対象のテキスト

        Returns:
            クリーニング済みテキスト
        """
        from app.services.text_normalizer import TextNormalizer
        return TextNormalizer().normalize(text)


    def chunk_text(
        self,
        text: str,
        chunk_size: int | None = None,
        overlap: int | None = None
    ) -> list[str]:
        """
        テキストをチャンクに分割する。

        AI設計書 §6 準拠のスライディングウィンドウ方式:
        - テキスト先頭から chunk_size 文字を切り出し
        - 次のウィンドウは (chunk_size - overlap) 文字進めた位置から開始
        - テキスト末尾まで繰り返す

        Args:
            text: 分割対象のテキスト（正規化済みであること）
            chunk_size: チャンクサイズ（省略時はコンストラクタの設定値）
            overlap: オーバーラップ文字数（省略時はコンストラクタの設定値）

        Returns:
            チャンク文字列のリスト（空テキストの場合は空リスト）
        """
        # パラメータのフォールバック
        _chunk_size = chunk_size or self.config.chunk_size
        _overlap = overlap or self.config.overlap

        # 空テキストチェック
        if not text or not text.strip():
            return []

        # テキストがチャンクサイズ以下の場合は全体を1チャンクとして返却
        if len(text) <= _chunk_size:
            return [text]

        # スライディングウィンドウ方式でチャンクを生成
        chunks: list[str] = []
        step = _chunk_size - _overlap  # 各ステップの進行量
        start = 0

        while start < len(text):
            # 現在位置から chunk_size 文字を切り出す
            end = start + _chunk_size
            chunk = text[start:end]

            # 空でないチャンクのみを追加
            if chunk.strip():
                chunks.append(chunk)

            # 次のチャンクの開始位置に移動
            start += step

            # 最後のチャンクが既にテキスト末尾に達していれば終了
            # （end がテキスト長以上 = すべて切り出し済み）
            if end >= len(text):
                break

        logger.info(
            f"チャンク分割完了: "
            f"テキスト長={len(text)}, "
            f"チャンク数={len(chunks)}, "
            f"chunk_size={_chunk_size}, "
            f"overlap={_overlap}"
        )

        return chunks
