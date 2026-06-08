# -*- coding: utf-8 -*-
"""DocumentParserService の形式別抽出テスト。"""

from pathlib import Path

import pytest

from app.services.document_parser import DocumentParserService


def test_parse_docx_paragraphs_and_tables(tmp_path: Path) -> None:
    from docx import Document

    path = tmp_path / "sample.docx"
    doc = Document()
    doc.add_paragraph("DOCX本文テキスト")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "表セルA"
    table.cell(0, 1).text = "表セルB"
    doc.save(path)

    text = DocumentParserService().parse_document(
        str(path),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

    assert "DOCX本文テキスト" in text
    assert "表セルA" in text
    assert "表セルB" in text


def test_parse_pptx_slide_text_and_table(tmp_path: Path) -> None:
    from pptx import Presentation

    path = tmp_path / "sample.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    slide.shapes.title.text = "PPTXタイトル"
    table_shape = slide.shapes.add_table(1, 2, 0, 0, 3000000, 800000)
    table_shape.table.cell(0, 0).text = "表A"
    table_shape.table.cell(0, 1).text = "表B"
    prs.save(path)

    text = DocumentParserService().parse_document(
        str(path),
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    )

    assert "PPTXタイトル" in text
    assert "表A" in text
    assert "表B" in text


def test_parse_xlsx_sheet_name_and_cells(tmp_path: Path) -> None:
    from openpyxl import Workbook

    path = tmp_path / "sample.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "売上一覧"
    ws["A1"] = "顧客"
    ws["B1"] = "金額"
    ws["A2"] = "A社"
    ws["B2"] = 1200
    wb.save(path)

    text = DocumentParserService().parse_document(
        str(path),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    assert "# Sheet: 売上一覧" in text
    assert "顧客" in text
    assert "A社" in text
    assert "1200" in text


def test_parse_xlsx_multiple_sheets_and_table_values(tmp_path: Path) -> None:
    from openpyxl import Workbook

    path = tmp_path / "multi.xlsx"
    wb = Workbook()
    sales = wb.active
    sales.title = "売上一覧"
    sales.append(["日付", "顧客名", "商品名", "金額"])
    sales.append(["2026-04-01", "A社", "部品X", 120000])
    summary = wb.create_sheet("集計")
    summary.append(["月", "売上合計", "備考"])
    summary.append(["4月", 210000, "目標達成"])
    wb.save(path)

    text = DocumentParserService().parse_document(
        str(path),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    assert "# Sheet: 売上一覧" in text
    assert "# Sheet: 集計" in text
    assert "| 日付 | 顧客名 | 商品名 | 金額 |" in text
    assert "| 2026-04-01 | A社 | 部品X | 120000 |" in text
    assert "| 4月 | 210000 | 目標達成 |" in text


def test_parse_empty_xlsx_does_not_raise(tmp_path: Path) -> None:
    from openpyxl import Workbook

    path = tmp_path / "empty.xlsx"
    wb = Workbook()
    wb.active.title = "空シート"
    wb.save(path)

    text = DocumentParserService().parse_document(
        str(path),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    assert "Excelファイルから十分なテキスト情報を抽出できませんでした。" in text
    assert "# Sheets: 空シート" in text


def test_parse_xlsx_uses_openpyxl_not_docling(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from openpyxl import Workbook

    path = tmp_path / "sample.xlsx"
    wb = Workbook()
    wb.active["A1"] = "Excel本文"
    wb.save(path)

    def fail_docling(*args, **kwargs):
        raise AssertionError("XLSX should not be parsed by Docling")

    parser = DocumentParserService()
    monkeypatch.setattr(parser, "_parse_with_docling", fail_docling)

    text = parser.parse_document(
        str(path),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    assert "Excel本文" in text


def test_parse_txt_with_cp932_fallback(tmp_path: Path) -> None:
    path = tmp_path / "sample.txt"
    path.write_bytes("テキスト本文".encode("cp932"))

    text = DocumentParserService().parse_document(str(path), "text/plain")

    assert "テキスト本文" in text


def test_parse_csv_with_cp932_fallback(tmp_path: Path) -> None:
    path = tmp_path / "sample.csv"
    path.write_bytes("顧客,金額\nA社,1200\n".encode("cp932"))

    text = DocumentParserService().parse_document(str(path), "text/csv")

    assert "顧客 | 金額" in text
    assert "A社 | 1200" in text


def test_parse_image_uses_ocr(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    path = tmp_path / "sample.png"
    path.write_bytes(b"\x89PNG\r\n\x1a\n")

    monkeypatch.setattr(
        "app.services.ocr_service.OCRService.extract_text_from_image",
        lambda self, image_path: "画像OCRテキスト",
    )

    text = DocumentParserService().parse_document(str(path), "image/png")

    assert "画像OCRテキスト" in text


def test_parse_unsupported_mime_raises(tmp_path: Path) -> None:
    path = tmp_path / "sample.bin"
    path.write_bytes(b"binary")

    with pytest.raises(ValueError):
        DocumentParserService().parse_document(str(path), "application/x-msdownload")


def test_docling_converter_is_reused(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.services.document_parser as parser_module

    class FakePdfPipelineOptions:
        def __init__(self, accelerator_options):
            self.accelerator_options = accelerator_options

    class FakeAcceleratorOptions:
        def __init__(self, device):
            self.device = device

    class FakeInputFormat:
        PDF = "pdf"

    class FakePdfFormatOption:
        def __init__(self, pipeline_options):
            self.pipeline_options = pipeline_options

    class FakeConverter:
        created = 0

        def __init__(self, format_options):
            FakeConverter.created += 1
            self.format_options = format_options

    monkeypatch.setattr(parser_module, "_DOCLING_AVAILABLE", True)
    monkeypatch.setattr(parser_module, "PdfPipelineOptions", FakePdfPipelineOptions)
    monkeypatch.setattr(parser_module, "AcceleratorOptions", FakeAcceleratorOptions)
    monkeypatch.setattr(parser_module, "InputFormat", FakeInputFormat)
    monkeypatch.setattr(parser_module, "PdfFormatOption", FakePdfFormatOption)
    monkeypatch.setattr(parser_module, "DocumentConverter", FakeConverter)
    monkeypatch.setattr(DocumentParserService, "_shared_converter", None)

    first = DocumentParserService()._get_converter()
    second = DocumentParserService()._get_converter()

    assert first is second
    assert FakeConverter.created == 1
