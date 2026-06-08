"""
text_normalizer.py - テキスト正規化サービス

AI設計書 §5「文書前処理設計」に準拠:
- 不要文字除去（連続改行、制御文字、空白のみ行）
- OCR結果との統合時にも使用する前処理パイプライン

Docling / EasyOCR で抽出された生テキストに含まれるノイズを除去し、
後続の Chunking 処理に適したクリーンなテキストを生成する。
"""

import re
import logging

logger = logging.getLogger(__name__)


class TextNormalizer:
    """
    テキスト正規化を行うクラス。

    主な責務:
    - 制御文字の除去（改行・タブは保持）
    - 連続改行の正規化（3行以上の空行を1空行に圧縮）
    - 空白のみの行の除去
    - Unicode正規化（全角/半角の統一など、必要に応じて拡張可能）

    使用箇所:
    - DocumentParserService: Docling 抽出テキストの後処理
    - OCRService: EasyOCR 認識結果の後処理
    """

    # ---------------------------------------------------------------
    # 制御文字パターン
    # ---------------------------------------------------------------
    # \x00-\x08: NULL～BS（バックスペース）
    # \x0b: 垂直タブ（VT）
    # \x0c: フォームフィード（FF）
    # \x0e-\x1f: シフトアウト～ユニットセパレータ
    # ※ \x09（タブ）, \x0a（改行 LF）, \x0d（復帰 CR）は保持する
    _CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

    # 空白のみの行を検出するパターン
    # 行頭から行末まで空白文字（スペース、タブ等）のみで構成される行
    _WHITESPACE_ONLY_LINE_PATTERN = re.compile(r"^[ \t]+$", re.MULTILINE)

    # 3つ以上の連続する改行を検出するパターン
    # 2つの改行（= 1つの空行）までは許容し、それ以上は圧縮する
    _CONSECUTIVE_NEWLINES_PATTERN = re.compile(r"\n{3,}")

    def normalize(self, text: str) -> str:
        """
        テキスト全体の正規化パイプラインを実行する。

        処理順序:
        1. 制御文字の除去（改行・タブは保持）
        2. 空白のみの行を除去
        3. 連続改行の圧縮（3行以上の空行 → 1空行）
        4. 先頭・末尾の余白をトリム

        Args:
            text: 正規化対象のテキスト

        Returns:
            正規化済みのクリーンなテキスト
        """
        if not text:
            return ""

        # Step 1: 制御文字を除去（\t, \n, \r は保持）
        result = self.remove_control_chars(text)

        # Step 2: 空白のみの行を除去
        result = self.remove_whitespace_only_lines(result)

        # Step 3: 連続改行を圧縮（3行以上 → 1空行 = \n\n）
        result = self.collapse_blank_lines(result)

        # Step 4: 先頭・末尾の余白をトリム
        result = result.strip()

        return result

    def remove_control_chars(self, text: str) -> str:
        """
        テキストから制御文字を除去する。

        改行（\\n, \\r）とタブ（\\t）は文書構造を保つために保持する。
        それ以外の制御文字（NULL, BEL, BS, VT, FF 等）は除去する。

        Args:
            text: 対象テキスト

        Returns:
            制御文字除去後のテキスト
        """
        return self._CONTROL_CHAR_PATTERN.sub("", text)

    def remove_whitespace_only_lines(self, text: str) -> str:
        """
        空白文字（スペース・タブ）のみで構成される行を除去する。

        完全に空の行（改行のみ）は保持し、
        スペースやタブのみの行は空行（改行のみ）に変換する。

        Args:
            text: 対象テキスト

        Returns:
            空白のみの行が除去されたテキスト
        """
        return self._WHITESPACE_ONLY_LINE_PATTERN.sub("", text)

    def collapse_blank_lines(self, text: str) -> str:
        """
        3つ以上連続する改行を2つに圧縮する。

        これにより、文書内の過剰な空行が1つの空行（= 2つの改行）に
        まとめられ、可読性と後続処理の効率が向上する。

        Args:
            text: 対象テキスト

        Returns:
            連続改行が圧縮されたテキスト
        """
        return self._CONSECUTIVE_NEWLINES_PATTERN.sub("\n\n", text)

    def merge_texts(self, *texts: str) -> str:
        """
        複数のテキスト（Docling抽出結果、OCR結果等）を統合し正規化する。

        AI設計書 §5:
        「OCR結果と統合」

        各テキストを改行で連結した後、全体を正規化する。

        Args:
            *texts: 統合対象のテキスト群

        Returns:
            統合・正規化済みのテキスト
        """
        # 空でないテキストのみをフィルタリング
        valid_texts = [t for t in texts if t and t.strip()]

        if not valid_texts:
            return ""

        # 各テキスト間に2つの改行（1空行）を挿入して連結
        merged = "\n\n".join(valid_texts)

        # 統合後のテキスト全体を正規化
        return self.normalize(merged)
