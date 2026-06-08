"""
document_parser.py - 文書解析サービス（Docling連携）

AI設計書 §1「AIアーキテクチャ」に準拠:
  文書 -> Docling -> 抽出テキスト -> ...

詳細設計書 §1「サーバ構成」の Parser Service に相当:
  - PDF, Word(docx), Excel(xlsx), PowerPoint(pptx) 等の構造化文書からのテキスト抽出
  - 画像ファイルの場合は OCRService へフォールバック
  - 抽出テキストの正規化（TextNormalizer）を自動適用

Embedding生成およびLLM呼び出しは本モジュールでは行わない。
"""

import logging
import csv
import threading
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.services.ocr_service import OCRService
from app.services.text_normalizer import TextNormalizer

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------
# Docling のインポートと利用可否フラグ
# ---------------------------------------------------------------
# Docling は大規模なライブラリのため、インストールされていない場合は
# フォールバック処理を行う。
try:
    from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    from docling.document_converter import DocumentConverter
    from docling.document_converter import PdfFormatOption
    _DOCLING_AVAILABLE = True
except ImportError:
    _DOCLING_AVAILABLE = False
    logger.warning(
        "Docling がインストールされていません。"
        "PDF等の構造化文書からのテキスト抽出は制限されます。"
    )


class DocumentParserService:
    """
    文書ファイルからテキストを抽出する統合パーサーサービス。

    処理フロー:
    1. MIMEタイプに基づいて処理分岐
       - 画像ファイル → OCRService
       - 構造化文書（PDF, docx等）→ Docling
    2. Docling でテキスト抽出を試行
    3. 抽出テキストが空の場合、画像としてOCRフォールバック
    4. TextNormalizer で正規化を適用
    5. クリーンなテキストを返却

    制約:
    - Embedding生成は行わない（Phase2-2で実装）
    - LLM呼び出しは行わない（Phase2-3で実装）
    """

    # Docling 対応MIMEタイプ（構造化文書）
    DOCLING_MIME_TYPES = frozenset([
        "application/pdf",
    ])

    DOCX_MIME_TYPES = frozenset([
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ])
    PPTX_MIME_TYPES = frozenset([
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ])
    XLSX_MIME_TYPES = frozenset([
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ])
    TEXT_MIME_TYPES = frozenset(["text/plain"])
    CSV_MIME_TYPES = frozenset(["text/csv", "application/csv"])

    # 全対応MIMEタイプ（Docling + OCR）
    ALL_SUPPORTED_MIME_TYPES = (
        DOCLING_MIME_TYPES
        | DOCX_MIME_TYPES
        | PPTX_MIME_TYPES
        | XLSX_MIME_TYPES
        | TEXT_MIME_TYPES
        | CSV_MIME_TYPES
        | OCRService.SUPPORTED_MIME_TYPES
    )

    MAX_EXCEL_ROWS_PER_SHEET = 200
    MAX_EXCEL_COLS_PER_SHEET = 50
    MAX_EXCEL_TOTAL_CHARS = 30000
    MAX_PPT_SHAPES_PER_SLIDE = 200

    _converter_lock = threading.Lock()
    _shared_converter: "DocumentConverter | None" = None

    def __init__(self):
        """
        DocumentParserService の初期化。

        依存サービス:
        - OCRService: 画像テキスト認識
        - TextNormalizer: テキスト正規化
        """
        self._ocr_service = OCRService()
        self._normalizer = TextNormalizer()

    def _get_converter(self) -> "DocumentConverter":
        """
        Docling DocumentConverter を遅延初期化して返す。

        初回呼び出し時にのみコンバーターを生成し、
        以降はキャッシュされたインスタンスを再利用する。

        Returns:
            初期化済みの DocumentConverter

        Raises:
            RuntimeError: Docling がインストールされていない場合
        """
        if not _DOCLING_AVAILABLE:
            raise RuntimeError(
                "Docling がインストールされていません。"
                "pip install docling でインストールしてください。"
            )

        if DocumentParserService._shared_converter is not None:
            logger.info("docling converter reused")
            logger.info("docling initialization skipped/reused")
            return DocumentParserService._shared_converter

        with DocumentParserService._converter_lock:
            if DocumentParserService._shared_converter is not None:
                logger.info("docling converter reused")
                logger.info("docling initialization skipped/reused")
                return DocumentParserService._shared_converter

            logger.info("docling converter initialized")
            pdf_options = PdfPipelineOptions(
                accelerator_options=AcceleratorOptions(device=AcceleratorDevice.CPU)
            )
            DocumentParserService._shared_converter = DocumentConverter(
                format_options={
                    InputFormat.PDF: PdfFormatOption(pipeline_options=pdf_options),
                }
            )
            return DocumentParserService._shared_converter

    def parse_document(self, file_path: str, mime_type: str) -> str:
        """
        指定されたファイルをパースし、正規化済みテキストを返却する。

        処理フロー:
        1. MIMEタイプを確認し対応可否を判定
        2. 画像ファイルの場合 → OCRService でテキスト抽出
        3. 構造化文書の場合 → Docling でテキスト抽出
        4. Docling の結果が空の場合 → OCRフォールバック（PDF画像等）
        5. TextNormalizer でテキスト正規化
        6. 正規化済みテキストを返却

        Args:
            file_path: 解析対象のファイルパス
            mime_type: ファイルのMIMEタイプ（Magic Bytesで判定済み）

        Returns:
            正規化済みの抽出テキスト

        Raises:
            FileNotFoundError: ファイルが存在しない場合
            ValueError: サポートされていないMIMEタイプの場合
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"ファイルが見つかりません: {file_path}")

        if mime_type not in self.ALL_SUPPORTED_MIME_TYPES:
            raise ValueError(
                f"サポートされていないファイル形式です: {mime_type}. "
                f"対応形式: {', '.join(sorted(self.ALL_SUPPORTED_MIME_TYPES))}"
            )

        file_type = self.get_file_type_label(mime_type, file_path)
        logger.info(f"text extraction start: file_type={file_type}")
        logger.info(f"文書解析開始: path={file_path}, mime={mime_type}")

        extracted_text = ""

        # -------------------------------------------------------
        # 画像ファイルの場合: OCRService で直接テキスト抽出
        # -------------------------------------------------------
        if self._ocr_service.is_supported(mime_type):
            logger.info("document parser route=file_type=image parser=ocr")
            logger.info(f"画像ファイルを検出: OCRServiceで処理します ({mime_type})")
            extracted_text = self._ocr_service.extract_text_from_image(file_path)

        # -------------------------------------------------------
        # テキストファイルの場合: 直接読み込み
        # -------------------------------------------------------
        elif mime_type in self.TEXT_MIME_TYPES:
            logger.info("document parser route=file_type=txt parser=stdlib")
            logger.info("テキストファイルを直接読み込みます")
            extracted_text = self._parse_text_file(file_path)

        elif mime_type in self.CSV_MIME_TYPES:
            logger.info("document parser route=file_type=csv parser=stdlib")
            logger.info("CSVファイルを読み込みます")
            extracted_text = self._parse_csv_file(file_path)

        elif mime_type in self.DOCX_MIME_TYPES:
            logger.info("document parser route=file_type=docx parser=python-docx")
            logger.info("DOCXファイルを読み込みます")
            extracted_text = self._parse_docx_file(file_path)

        elif mime_type in self.PPTX_MIME_TYPES:
            logger.info("document parser route=file_type=pptx parser=python-pptx")
            logger.info("PPTXファイルを読み込みます")
            extracted_text = self._parse_pptx_file(file_path)

        elif mime_type in self.XLSX_MIME_TYPES:
            logger.info("document parser route=file_type=xlsx parser=openpyxl")
            logger.info("XLSXファイルを読み込みます")
            extracted_text = self._parse_xlsx_file(file_path)

        # -------------------------------------------------------
        # 構造化文書の場合: Docling でテキスト抽出
        # -------------------------------------------------------
        else:
            logger.info("document parser route=file_type=pdf parser=docling")
            extracted_text = self._parse_with_docling(file_path)

            # Docling でテキストが抽出できなかった場合のフォールバック
            # （スキャン画像PDF等ではテキストレイヤーがない場合がある）
            if not extracted_text or not extracted_text.strip():
                logger.warning(
                    f"Docling でテキスト抽出が空でした。"
                    f"OCRフォールバックを実行します: {file_path}"
                )
                try:
                    extracted_text = self._ocr_service.extract_text_from_image(file_path)
                except Exception as ocr_err:
                    logger.error(f"OCRフォールバックも失敗しました: {ocr_err}")
                    extracted_text = ""

        # -------------------------------------------------------
        # テキスト正規化（AI設計書 §5: 不要文字除去）
        # -------------------------------------------------------
        normalized_text = self._normalizer.normalize(extracted_text)

        logger.info(
            f"文書解析完了: path={file_path}, "
            f"抽出文字数={len(extracted_text)}, "
            f"正規化後文字数={len(normalized_text)}"
        )
        logger.info(f"text extraction complete: file_type={file_type} chars={len(normalized_text)}")

        return normalized_text

    def _parse_with_docling(self, file_path: str) -> str:
        """
        Docling を用いて構造化文書からテキストを抽出する。

        AI設計書 §1:
        「文書 -> Docling -> 抽出テキスト」

        Args:
            file_path: 解析対象のファイルパス

        Returns:
            抽出されたテキスト
        """
        try:
            converter = self._get_converter()

            logger.info(f"Docling でテキスト抽出開始: {file_path}")

            # Docling で文書を変換
            result = converter.convert(file_path)

            # Markdown形式でテキストを取得
            # （Docling は文書構造を保持したMarkdownテキストを生成する）
            text = result.document.export_to_markdown()

            logger.info(
                f"Docling テキスト抽出完了: {file_path}, "
                f"文字数={len(text) if text else 0}"
            )

            return text or ""

        except RuntimeError:
            # Docling がインストールされていない場合
            raise
        except Exception as e:
            logger.error(f"Docling でのテキスト抽出に失敗: {file_path}, error={e}")
            return ""

    def _parse_text_file(self, file_path: str) -> str:
        """
        プレーンテキストファイルを直接読み込む。

        エンコーディングは UTF-8 を優先し、
        デコードエラー時は代替文字で置換する。

        Args:
            file_path: テキストファイルのパス

        Returns:
            ファイルの内容（文字列）
        """
        for encoding in ("utf-8", "utf-8-sig", "cp932"):
            try:
                with open(file_path, "r", encoding=encoding) as f:
                    return f.read()
            except UnicodeDecodeError:
                continue
            except Exception as e:
                logger.error(f"テキストファイルの読み込みに失敗: {file_path}, error={e}")
                return ""
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()

    def _parse_csv_file(self, file_path: str) -> str:
        """CSVを行単位のテキストに変換する。"""
        for encoding in ("utf-8", "utf-8-sig", "cp932"):
            try:
                with open(file_path, "r", encoding=encoding, newline="") as f:
                    reader = csv.reader(f)
                    lines = []
                    for index, row in enumerate(reader, start=1):
                        if index > self.MAX_EXCEL_ROWS_PER_SHEET:
                            lines.append("...（行数上限により省略）")
                            break
                        values = [cell.strip() for cell in row if cell and cell.strip()]
                        if values:
                            lines.append(" | ".join(values))
                    return "\n".join(lines)
            except UnicodeDecodeError:
                continue
            except Exception as e:
                logger.error(f"CSVファイルの読み込みに失敗: {file_path}, error={e}")
                return ""
        return ""

    def _parse_docx_file(self, file_path: str) -> str:
        """DOCXの段落と表からテキストを抽出する。"""
        try:
            from docx import Document
        except ImportError as e:
            raise RuntimeError("python-docx がインストールされていません。") from e

        doc = Document(file_path)
        lines: list[str] = []
        for paragraph in doc.paragraphs:
            text = paragraph.text.strip()
            if text:
                lines.append(text)

        for table in doc.tables:
            for row in table.rows:
                values = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if values:
                    lines.append(" | ".join(values))

        return "\n".join(lines)

    def _parse_pptx_file(self, file_path: str) -> str:
        """PPTXのスライド内テキスト・表・可能ならノートを抽出する。"""
        try:
            from pptx import Presentation
        except ImportError as e:
            raise RuntimeError("python-pptx がインストールされていません。") from e

        prs = Presentation(file_path)
        lines: list[str] = []
        for slide_index, slide in enumerate(prs.slides, start=1):
            lines.append(f"[Slide {slide_index}]")
            shape_count = 0
            for shape in slide.shapes:
                shape_count += 1
                if shape_count > self.MAX_PPT_SHAPES_PER_SLIDE:
                    lines.append("...（shape数上限により省略）")
                    break
                if hasattr(shape, "text") and shape.text.strip():
                    lines.append(shape.text.strip())
                if getattr(shape, "has_table", False):
                    for row in shape.table.rows:
                        values = [
                            cell.text.strip()
                            for cell in row.cells
                            if cell.text and cell.text.strip()
                        ]
                        if values:
                            lines.append(" | ".join(values))
            try:
                notes_text_frame = slide.notes_slide.notes_text_frame
                notes_text = notes_text_frame.text.strip()
                if notes_text:
                    lines.append(f"[Notes] {notes_text}")
            except Exception:
                pass

        return "\n".join(lines)

    def _parse_xlsx_file(self, file_path: str) -> str:
        """XLSXのセル値をシート名付きで抽出する。"""
        try:
            from openpyxl import load_workbook
        except ImportError as e:
            raise RuntimeError("openpyxl がインストールされていません。") from e

        logger.info("xlsx extraction start")
        workbook = load_workbook(file_path, read_only=True, data_only=False)
        lines: list[str] = []
        total_rows = 0
        total_chars = 0
        try:
            for sheet in workbook.worksheets:
                if total_chars >= self.MAX_EXCEL_TOTAL_CHARS:
                    lines.append("...（文字数上限により以降のシートを省略）")
                    break

                sheet_lines: list[str] = [f"# Sheet: {sheet.title}"]
                sheet_rows = 0
                max_row = min(sheet.max_row or 0, self.MAX_EXCEL_ROWS_PER_SHEET)
                max_col = min(sheet.max_column or 0, self.MAX_EXCEL_COLS_PER_SHEET)
                for row in sheet.iter_rows(
                    min_row=1,
                    max_row=max_row,
                    min_col=1,
                    max_col=max_col,
                    values_only=True,
                ):
                    values = [self._format_cell_value(value) for value in row]
                    if any(values):
                        compact_values = self._trim_trailing_empty_cells(values)
                        row_text = "| " + " | ".join(compact_values) + " |"
                        if total_chars + len(row_text) > self.MAX_EXCEL_TOTAL_CHARS:
                            sheet_lines.append("...（文字数上限により省略）")
                            total_chars += len(sheet_lines[-1])
                            break
                        sheet_lines.append(row_text)
                        sheet_rows += 1
                        total_rows += 1
                        total_chars += len(row_text)
                if (sheet.max_row or 0) > self.MAX_EXCEL_ROWS_PER_SHEET:
                    sheet_lines.append("...（行数上限により省略）")

                if sheet_rows:
                    lines.extend(sheet_lines)
                else:
                    lines.append(f"# Sheet: {sheet.title}")
                    lines.append("（空シート、または抽出可能なセル値なし）")
        finally:
            workbook.close()

        text = "\n".join(lines).strip()
        if total_rows == 0:
            sheet_names = ", ".join(sheet.title for sheet in workbook.worksheets) or "unknown"
            text = (
                "Excelファイルから十分なテキスト情報を抽出できませんでした。"
                f"\n# Sheets: {sheet_names}"
            )

        logger.info(
            f"xlsx extraction complete sheets={len(workbook.worksheets)} "
            f"rows={total_rows} chars={len(text)}"
        )
        logger.info(
            f"xlsx extraction chars={len(text)} sheets={len(workbook.worksheets)} "
            f"non_empty_rows={total_rows}"
        )
        return text

    @staticmethod
    def _format_cell_value(value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, datetime):
            return value.strftime("%Y-%m-%d %H:%M:%S")
        if isinstance(value, date):
            return value.strftime("%Y-%m-%d")
        if isinstance(value, time):
            return value.strftime("%H:%M:%S")
        if isinstance(value, float):
            return str(int(value)) if value.is_integer() else str(value)
        if isinstance(value, Decimal):
            return format(value, "f")
        return str(value).strip()

    @staticmethod
    def _trim_trailing_empty_cells(values: list[str]) -> list[str]:
        trimmed = list(values)
        while trimmed and not trimmed[-1]:
            trimmed.pop()
        return trimmed

    def is_supported(self, mime_type: str) -> bool:
        """
        指定されたMIMEタイプが本サービスで処理可能かどうかを判定する。

        Args:
            mime_type: 判定対象のMIMEタイプ

        Returns:
            True: 対応, False: 非対応
        """
        return mime_type in self.ALL_SUPPORTED_MIME_TYPES

    @staticmethod
    def get_file_type_label(mime_type: str, file_path: str | None = None) -> str:
        suffix = Path(file_path).suffix.lower() if file_path else ""
        if mime_type == "application/pdf" or suffix == ".pdf":
            return "pdf"
        if mime_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document" or suffix == ".docx":
            return "docx"
        if mime_type == "application/vnd.openxmlformats-officedocument.presentationml.presentation" or suffix == ".pptx":
            return "pptx"
        if mime_type == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" or suffix == ".xlsx":
            return "xlsx"
        if mime_type in {"image/png", "image/jpeg", "image/tiff"} or suffix in {".png", ".jpg", ".jpeg", ".tiff", ".tif"}:
            return "image"
        if mime_type == "text/csv" or suffix == ".csv":
            return "csv"
        if mime_type == "text/plain" or suffix == ".txt":
            return "txt"
        return "unknown"
