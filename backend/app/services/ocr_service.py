"""
ocr_service.py - OCRサービス（EasyOCR連携）

AI設計書 §5「文書前処理設計」に準拠:
- 画像ファイル（JPEG, PNG, TIFF）からのテキスト認識
- Doclingでテキスト抽出が困難なスキャン画像ドキュメントのフォールバック
- OCR結果はテキスト正規化パイプラインを通じてクリーニングされる

技術要件:
- EasyOCR を使用（日本語・英語対応）
- GPU対応（利用可能な場合は自動的にGPUを使用）

Embedding生成およびLLM呼び出しは本モジュールでは行わない。
"""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------
# EasyOCR のインポートと遅延初期化
# ---------------------------------------------------------------
# EasyOCR は初期化時にモデルをロードするため、
# モジュールレベルでのインスタンス化は避け、
# 遅延初期化パターンを使用する。
try:
    import easyocr
    _EASYOCR_AVAILABLE = True
except ImportError:
    _EASYOCR_AVAILABLE = False
    logger.warning(
        "EasyOCR がインストールされていません。"
        "画像からのテキスト抽出は利用できません。"
    )


class OCRService:
    """
    EasyOCR を用いた画像からのテキスト認識（OCR）サービス。

    主な責務:
    - 画像ファイル（JPEG, PNG, TIFF）からのテキスト抽出
    - 日本語・英語の多言語テキスト認識
    - 認識結果の信頼度に基づくフィルタリング

    使用箇所:
    - DocumentParserService: 画像ファイルのパース時
    - DocumentParserService: Docling抽出テキストが空の場合のフォールバック

    制約:
    - Embedding生成は行わない（Phase2-2で実装）
    - LLM呼び出しは行わない（Phase2-3で実装）
    """

    # OCR 対応MIMEタイプ
    SUPPORTED_MIME_TYPES = frozenset([
        "image/jpeg",
        "image/png",
        "image/tiff",
    ])

    def __init__(
        self,
        languages: list[str] | None = None,
        gpu: bool = True,
        confidence_threshold: float = 0.3
    ):
        """
        OCRサービスの初期化。

        Args:
            languages: 認識対象言語のリスト（デフォルト: 日本語+英語）
            gpu: GPU使用フラグ（True=利用可能時に使用）
            confidence_threshold: 認識結果の信頼度閾値（これ未満は除外）
        """
        self._languages = languages or ["ja", "en"]
        self._gpu = gpu
        self._confidence_threshold = confidence_threshold
        # EasyOCR Reader の遅延初期化用
        self._reader: "easyocr.Reader | None" = None

    def _get_reader(self) -> "easyocr.Reader":
        """
        EasyOCR Reader を遅延初期化して返す。

        モデルのロードは初回呼び出し時にのみ行われ、
        以降はキャッシュされたインスタンスを再利用する。
        これにより、アプリケーション起動時の遅延を防ぐ。

        Returns:
            初期化済みの EasyOCR Reader

        Raises:
            RuntimeError: EasyOCR がインストールされていない場合
        """
        if not _EASYOCR_AVAILABLE:
            raise RuntimeError(
                "EasyOCR がインストールされていません。"
                "pip install easyocr でインストールしてください。"
            )

        if self._reader is None:
            logger.info(
                f"EasyOCR Reader を初期化中... "
                f"言語={self._languages}, GPU={self._gpu}"
            )
            self._reader = easyocr.Reader(
                self._languages,
                gpu=self._gpu
            )
            logger.info("EasyOCR Reader の初期化完了")

        return self._reader

    def extract_text_from_image(self, image_path: str) -> str:
        """
        画像ファイルから EasyOCR を用いてテキストを抽出する。

        認識結果は信頼度（confidence）でフィルタリングされ、
        閾値以上の結果のみがテキストとして返却される。

        Args:
            image_path: 画像ファイルのパス

        Returns:
            抽出されたテキスト（改行区切り）

        Raises:
            FileNotFoundError: 指定されたファイルが存在しない場合
            RuntimeError: EasyOCR が利用できない場合
        """
        path = Path(image_path)
        if not path.exists():
            raise FileNotFoundError(f"画像ファイルが見つかりません: {image_path}")

        logger.info(f"OCR処理開始: {image_path}")

        reader = self._get_reader()

        # EasyOCR でテキスト認識を実行
        # readtext() は [(bbox, text, confidence), ...] のリストを返す
        results = reader.readtext(str(path))

        # 信頼度に基づいてフィルタリングし、テキストのみを抽出
        extracted_lines: list[str] = []
        for bbox, text, confidence in results:
            if confidence >= self._confidence_threshold:
                extracted_lines.append(text)
            else:
                logger.debug(
                    f"低信頼度のため除外: text='{text[:30]}...', "
                    f"confidence={confidence:.3f} < {self._confidence_threshold}"
                )

        # 改行で結合して返却
        extracted_text = "\n".join(extracted_lines)

        logger.info(
            f"OCR処理完了: {image_path}, "
            f"認識行数={len(extracted_lines)}, "
            f"総文字数={len(extracted_text)}"
        )

        return extracted_text

    def is_supported(self, mime_type: str) -> bool:
        """
        指定されたMIMEタイプがOCR対応かどうかを判定する。

        Args:
            mime_type: 判定対象のMIMEタイプ

        Returns:
            True: OCR対応, False: 非対応
        """
        return mime_type in self.SUPPORTED_MIME_TYPES
