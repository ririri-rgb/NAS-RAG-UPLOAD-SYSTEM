# -*- coding: utf-8 -*-
"""
TextNormalizer ユニットテスト

TextNormalizer のテキスト正規化処理を検証するテストモジュールです。

テスト対象:
- 制御文字の除去（\\x00-\\x08, \\x0b, \\x0c, \\x0e-\\x1f）
- 改行（\\n）とタブ（\\t）の保持
- 連続する空白行の圧縮
- 空白文字のみで構成される行の除去
- 上記すべてを組み合わせた統合テスト

テスト方針:
- DB 接続不要の純粋な単体テスト（pytest のみ使用）
- 各正規化ルールを個別に検証した上で、統合テストで全体動作を確認
"""

import pytest

from app.services.text_normalizer import TextNormalizer


# =========================================================================
# TextNormalizer のテスト
# =========================================================================


class TestTextNormalizer:
    """TextNormalizer の正規化処理を検証するテストクラス"""

    def test_normalize_removes_control_chars(self) -> None:
        """
        制御文字（\\x00-\\x08, \\x0b, \\x0c, \\x0e-\\x1f）が除去されることを検証

        ASCII制御文字はテキスト処理やベクトル生成に悪影響を及ぼすため、
        正規化の最初の段階で除去する必要があります。
        """
        # テスト入力: 各種制御文字を含むテキスト
        # \\x00(NUL), \\x01(SOH), \\x02(STX), \\x07(BEL), \\x08(BS)
        # \\x0b(VT), \\x0c(FF), \\x0e(SO), \\x0f(SI), \\x1f(US)
        input_text = (
            "Hello\x00\x01\x02World\x07\x08"
            "\x0bTest\x0c"
            "\x0e\x0fNormalize\x1f"
        )
        result = TextNormalizer().normalize(input_text)

        # 全ての対象制御文字が除去されていることを確認
        for code in range(0x00, 0x09):  # \\x00 - \\x08
            assert chr(code) not in result, (
                f"制御文字 \\x{code:02x} が除去されていません"
            )
        assert "\x0b" not in result, "制御文字 \\x0b (VT) が除去されていません"
        assert "\x0c" not in result, "制御文字 \\x0c (FF) が除去されていません"
        for code in range(0x0E, 0x20):  # \\x0e - \\x1f
            assert chr(code) not in result, (
                f"制御文字 \\x{code:02x} が除去されていません"
            )

        # 通常の文字列は保持されていること
        assert "Hello" in result
        assert "World" in result
        assert "Test" in result
        assert "Normalize" in result

    def test_normalize_preserves_newlines_and_tabs(self) -> None:
        """
        改行（\\n）とタブ（\\t）が正規化後も保持されることを検証

        改行とタブは文書構造を表現する重要な文字であるため、
        制御文字の除去対象から除外し、保持する必要があります。
        """
        # テスト入力: 改行とタブを含む通常のテキスト
        input_text = "Line1\n\tIndented Line2\nLine3"
        result = TextNormalizer().normalize(input_text)

        # 改行が保持されていること
        assert "\n" in result, "改行文字が保持されていません"
        # タブが保持されていること
        assert "\t" in result, "タブ文字が保持されていません"
        # テキスト構造が維持されていること
        assert "Line1" in result
        assert "Indented Line2" in result
        assert "Line3" in result

    def test_normalize_collapses_blank_lines(self) -> None:
        """
        連続する空行が1つの空行に圧縮されることを検証

        文書抽出時に多数の空行が含まれることがあり、
        チャンクの品質やサイズ効率を損なうため圧縮します。
        3行以上の連続空行は1つの区切り（\\n\\n）に統合します。
        """
        # テスト入力: 多数の連続空行を含むテキスト
        input_text = "Paragraph1\n\n\n\n\nParagraph2\n\n\nParagraph3"
        result = TextNormalizer().normalize(input_text)

        # 3つ以上の連続改行が存在しないことを確認
        assert "\n\n\n" not in result, "3つ以上の連続改行が残っています"

        # テキスト内容は保持されていること
        assert "Paragraph1" in result
        assert "Paragraph2" in result
        assert "Paragraph3" in result

    def test_normalize_strips_whitespace_lines(self) -> None:
        """
        空白文字（スペース・タブ）のみで構成される行が除去されることを検証

        スペースやタブだけの行は意味のある内容を持たないため、
        正規化時に除去してチャンクの品質を高めます。
        """
        # テスト入力: 空白のみの行を含むテキスト
        input_text = "Content1\n   \n\t\t\nContent2\n \t \nContent3"
        result = TextNormalizer().normalize(input_text)

        # 空白のみの行が除去されていることを確認
        lines = result.split("\n")
        for line in lines:
            if line:  # 空文字列の行（改行の結果）は許容
                assert line.strip() != "", (
                    f"空白のみの行が残っています: '{line}'"
                )

        # テキスト内容は保持されていること
        assert "Content1" in result
        assert "Content2" in result
        assert "Content3" in result

    def test_normalize_full_pipeline(self) -> None:
        """
        全ての正規化ルールを組み合わせた統合テスト

        制御文字の除去、改行・タブの保持、空行の圧縮、
        空白行の除去が同時に正しく動作することを検証します。
        実際の文書処理で遭遇するノイズを模擬したテストです。
        """
        # テスト入力: 全種類のノイズを含むテキスト
        input_text = (
            "タイトル\x00\x01\n"       # 制御文字を含む行
            "\n"                         # 空行
            "\n"                         # 空行（連続）
            "\n"                         # 空行（連続）
            "   \n"                      # 空白のみの行
            "\t\t\n"                     # タブのみの行
            "本文テキスト\x0b\x0c\n"    # 制御文字を含む本文
            "\t箇条書き項目\n"           # タブ付きの正常行
            "\x0e\x0f\n"                # 制御文字のみの行
            "\n"                         # 空行
            "\n"                         # 空行（連続）
            "\n"                         # 空行（連続）
            "最終行\x1f"                # 末尾に制御文字
        )
        result = TextNormalizer().normalize(input_text)

        # --- 制御文字の除去を確認 ---
        for code in range(0x00, 0x09):
            assert chr(code) not in result
        assert "\x0b" not in result
        assert "\x0c" not in result
        for code in range(0x0E, 0x20):
            assert chr(code) not in result

        # --- 改行・タブの保持を確認 ---
        assert "\n" in result, "改行が保持されていません"

        # --- 3つ以上の連続改行が圧縮されていることを確認 ---
        assert "\n\n\n" not in result, "連続改行が圧縮されていません"

        # --- テキスト内容の保持を確認 ---
        assert "タイトル" in result
        assert "本文テキスト" in result
        assert "箇条書き項目" in result
        assert "最終行" in result

        # --- 空白のみの行が除去されていることを確認 ---
        lines = result.split("\n")
        for line in lines:
            if line:
                assert line.strip() != "", (
                    f"空白のみの行が残っています: '{line}'"
                )
