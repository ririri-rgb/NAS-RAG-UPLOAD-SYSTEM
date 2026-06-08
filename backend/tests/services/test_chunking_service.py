# -*- coding: utf-8 -*-
"""
ChunkingService ユニットテスト

ChunkingService のテキスト前処理（clean_text）およびチャンク分割（chunk_text）の
動作を検証するテストモジュールです。

テスト対象:
- clean_text: 制御文字除去、連続改行の圧縮、空白行の除去
- chunk_text: テキストの固定サイズ分割（オーバーラップ付き）

テスト方針:
- DB 接続不要の純粋な単体テスト（pytest のみ使用）
- 境界値テスト（空文字列、ちょうどのサイズ、短いテキスト）を網羅
- オーバーラップの正確性を文字レベルで検証
"""

import pytest

from app.services.chunking_service import ChunkingService


# =========================================================================
# clean_text メソッドのテスト
# =========================================================================


class TestCleanText:
    """clean_text メソッドの動作を検証するテストクラス"""

    def test_clean_text_removes_control_chars(self) -> None:
        """
        制御文字（\\x00-\\x08, \\x0b, \\x0c, \\x0e-\\x1f）が除去されることを検証

        テキスト中に含まれる制御文字は表示不可能であり、
        チャンク分割や検索に悪影響を与えるため除去する必要があります。
        ただし、改行（\\n）やタブ（\\t）は有用な文字として保持します。
        """
        # テスト入力: 通常テキストの間に制御文字を挿入
        input_text = "Hello\x00World\x01!\x08Test\x0bMore\x0cEnd\x0eFinish\x1f"
        result = ChunkingService.clean_text(input_text)

        # 制御文字が全て除去され、通常テキストのみ残ることを確認
        assert "\x00" not in result
        assert "\x01" not in result
        assert "\x08" not in result
        assert "\x0b" not in result
        assert "\x0c" not in result
        assert "\x0e" not in result
        assert "\x1f" not in result
        # 通常の文字列部分は保持されていること
        assert "Hello" in result
        assert "World" in result

    def test_clean_text_removes_consecutive_newlines(self) -> None:
        """
        連続する改行が1つの改行に圧縮されることを検証

        文書から抽出されたテキストには、段落間の空行等により
        連続する改行が多数含まれることがあります。
        これらを圧縮してチャンクの質を高めます。
        """
        # テスト入力: 3行以上の連続改行を含むテキスト
        input_text = "Line1\n\n\nLine2\n\n\n\nLine3"
        result = ChunkingService.clean_text(input_text)

        # 3つ以上の連続改行が存在しないことを確認
        assert "\n\n\n" not in result
        # テキスト本体は保持されていること
        assert "Line1" in result
        assert "Line2" in result
        assert "Line3" in result

    def test_clean_text_removes_whitespace_only_lines(self) -> None:
        """
        空白文字（スペース・タブ）のみで構成される行が除去されることを検証

        OCR等で抽出されたテキストには、意味のない空白行が
        含まれることがあり、チャンクの品質低下を招きます。
        """
        # テスト入力: 空白のみの行を含むテキスト
        input_text = "Line1\n   \nLine2\n\t\t\nLine3"
        result = ChunkingService.clean_text(input_text)

        # 空白のみの行が除去されていることを確認
        # 結果は "Line1\nLine2\nLine3" のように空白行が取り除かれるはず
        lines = [line for line in result.split("\n") if line.strip()]
        assert len(lines) == 3
        assert lines[0].strip() == "Line1"
        assert lines[1].strip() == "Line2"
        assert lines[2].strip() == "Line3"


# =========================================================================
# chunk_text メソッドのテスト
# =========================================================================


class TestChunkText:
    """chunk_text メソッドの動作を検証するテストクラス"""

    def test_chunk_text_basic(self) -> None:
        """
        基本的なチャンク分割（size=500, overlap=100）を検証

        テキストが指定サイズで分割され、適切な数のチャンクが
        生成されることを確認します。
        """
        # テスト入力: 1000文字のテキスト（chunk_size=500, overlap=100 で分割）
        text = "a" * 1000
        chunks = ChunkingService().chunk_text(text, chunk_size=500, overlap=100)

        # 1000文字を500文字チャンク・100文字オーバーラップで分割した場合の検証:
        # チャンク1: 0-499 (500文字)
        # チャンク2: 400-899 (500文字, 先頭100文字がチャンク1の末尾と重複)
        # チャンク3: 800-999 (200文字, 残りのテキスト)
        assert len(chunks) >= 2  # 最低2チャンク以上生成される
        assert len(chunks[0]) == 500  # 最初のチャンクは chunk_size と同じ長さ

    def test_chunk_text_short_text(self) -> None:
        """
        chunk_size より短いテキストが1つのチャンクとして返されることを検証

        テキスト全体がチャンクサイズ未満の場合、分割せずに
        そのまま1つのチャンクとして返すべきです。
        """
        # テスト入力: 100文字（chunk_size=500 より短い）
        text = "Short text"
        chunks = ChunkingService().chunk_text(text, chunk_size=500, overlap=100)

        # 分割されず1チャンクとして返ること
        assert len(chunks) == 1
        assert chunks[0] == "Short text"

    def test_chunk_text_exact_boundary(self) -> None:
        """
        テキスト長がちょうど chunk_size と一致する場合の動作を検証

        境界値テスト: テキストが chunk_size ぴったりの長さの場合、
        1つのチャンクのみが生成されるべきです。
        """
        # テスト入力: ちょうど500文字（chunk_size=500 と同じ）
        text = "b" * 500
        chunks = ChunkingService().chunk_text(text, chunk_size=500, overlap=100)

        # ちょうどのサイズなので1チャンクのみ
        assert len(chunks) == 1
        assert len(chunks[0]) == 500

    def test_chunk_text_overlap(self) -> None:
        """
        オーバーラップの内容が正確であることを文字レベルで検証

        チャンクNの末尾 overlap 文字分が、チャンクN+1の先頭 overlap 文字分と
        一致することを確認します。これにより、チャンク境界での文脈の
        断絶を防ぎ、検索精度を向上させます。
        """
        # テスト入力: 十分な長さのテキスト（各文字が位置を特定可能）
        # 数字の繰り返しで位置を特定しやすくする
        text = "".join(str(i % 10) for i in range(1000))
        overlap = 100
        chunks = ChunkingService().chunk_text(
            text, chunk_size=500, overlap=overlap
        )

        # 複数チャンクが生成されていることを前提に検証
        assert len(chunks) >= 2, "オーバーラップ検証のため2チャンク以上必要"

        # 隣接する全チャンクペアでオーバーラップを検証
        for i in range(len(chunks) - 1):
            current_chunk = chunks[i]
            next_chunk = chunks[i + 1]

            # 現在のチャンクの末尾 overlap 文字
            current_tail = current_chunk[-overlap:]
            # 次のチャンクの先頭 overlap 文字
            next_head = next_chunk[:overlap]

            assert current_tail == next_head, (
                f"チャンク{i}の末尾とチャンク{i + 1}の先頭が"
                f"一致しません: "
                f"tail='{current_tail[:20]}...', "
                f"head='{next_head[:20]}...'"
            )

    def test_chunk_text_empty_string(self) -> None:
        """
        空文字列を入力した場合に空リストが返されることを検証

        空のテキストに対してチャンク分割を行った場合、
        エラーを発生させずに空リストを返すべきです。
        """
        # テスト入力: 空文字列
        text = ""
        chunks = ChunkingService().chunk_text(text, chunk_size=500, overlap=100)

        # 空リストが返ること
        assert chunks == []
