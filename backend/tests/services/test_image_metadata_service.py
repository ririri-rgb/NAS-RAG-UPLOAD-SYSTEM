import asyncio
import json

import httpx
from app.schemas.llm_schemas import DocumentMetadataSchema
from app.services.image_metadata_service import ImageMetadataService


def test_image_metadata_schema_accepts_image_document_type() -> None:
    metadata = DocumentMetadataSchema(
        title="画像ファイル",
        summary="画像の内容説明です。",
        document_type="画像",
    )

    assert metadata.document_type == "画像"


def test_image_metadata_fallback_without_ocr_text_completes() -> None:
    service = ImageMetadataService()

    result = service._fallback_from_ocr("")

    assert result.used_fallback is True
    assert result.metadata.title == "画像ファイル"
    assert result.metadata.document_type == "画像"
    assert result.metadata.keywords == ["画像", "OCR未検出"]
    assert "メタデータの自動生成に失敗しました。" not in result.metadata.summary
    assert result.metadata_model == "static-fallback"
    assert result.vision_model is None


def test_image_metadata_fallback_uses_ocr_text() -> None:
    service = ImageMetadataService()

    result = service._fallback_from_ocr("株式会社ABC 採用面接 サービス説明")

    assert result.used_fallback is True
    assert result.metadata.document_type == "画像"
    assert "株式会社ABC" in result.metadata.summary
    assert "画像" in result.metadata.keywords
    assert "OCR" in result.metadata.keywords
    assert "メタデータの自動生成に失敗しました。" not in result.metadata.summary
    assert result.metadata_model == "ocr-fallback"


def test_selects_first_installed_vision_candidate(monkeypatch) -> None:
    service = ImageMetadataService()

    async def fake_list_installed_models() -> set[str]:
        return {"qwen3:14b", "gemma4:latest"}

    monkeypatch.setattr(service, "_list_installed_models", fake_list_installed_models)

    selected = asyncio.run(service._select_vision_model())

    assert selected == "gemma4:latest"


def test_vision_success_records_model(monkeypatch, tmp_path) -> None:
    image_path = tmp_path / "sample.png"
    image_path.write_bytes(b"fake image bytes")
    service = ImageMetadataService()

    async def fake_select_vision_model() -> str:
        return "gemma4:latest"

    async def fake_generate_with_vision_model(path: str, model: str, ocr_text: str) -> DocumentMetadataSchema:
        assert path == str(image_path)
        assert model == "gemma4:latest"
        assert ocr_text == ""
        return DocumentMetadataSchema(
            title="会議ホワイトボード",
            summary="ホワイトボードに会議メモが書かれている画像です。",
            keywords=["画像", "会議", "ホワイトボード"],
            entities=[],
            department="unknown",
            document_type="画像",
            business_category="unknown",
        )

    monkeypatch.setattr(service, "_select_vision_model", fake_select_vision_model)
    monkeypatch.setattr(service, "_generate_with_vision_model", fake_generate_with_vision_model)

    result = asyncio.run(service.generate_metadata(str(image_path), ""))

    assert result.used_fallback is False
    assert result.metadata.summary == "ホワイトボードに会議メモが書かれている画像です。"
    assert result.metadata_model == "gemma4:latest"
    assert result.vision_model == "gemma4:latest"


def test_vision_request_sends_image_and_ocr_text(tmp_path) -> None:
    image_path = tmp_path / "sample.png"
    image_path.write_bytes(b"fake image bytes")
    captured: dict[str, object] = {}
    response_payload = {
        "response": DocumentMetadataSchema(
            title="検査画像",
            summary="設備の検査結果を示す画像です。",
            keywords=["画像", "設備", "検査"],
            entities=[],
            department="品質保証部",
            document_type="画像",
            business_category="品質管理",
        ).model_dump_json()
    }

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        payload = json.loads(request.content.decode("utf-8"))
        captured["payload"] = payload
        return httpx.Response(200, json=response_payload)

    transport = httpx.MockTransport(handler)

    async def run() -> DocumentMetadataSchema:
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://127.0.0.1:11434",
        ) as client:
            service = ImageMetadataService(client=client)
            return await service._generate_with_vision_model(
                str(image_path),
                "gemma4:e4b",
                "OCRで抽出された文字列",
            )

    metadata = asyncio.run(run())
    payload = captured["payload"]

    assert metadata.document_type == "画像"
    assert captured["url"] == "http://127.0.0.1:11434/api/generate"
    assert payload["model"] == "gemma4:e4b"
    assert payload["images"]
    assert "OCRで抽出された文字列" in payload["prompt"]


def test_vision_empty_response_falls_back_with_reason(monkeypatch, tmp_path, caplog) -> None:
    image_path = tmp_path / "sample.png"
    image_path.write_bytes(b"fake image bytes")
    service = ImageMetadataService()

    async def fake_select_vision_model() -> str:
        return "gemma4:e4b"

    async def fake_generate_with_vision_model(path: str, model: str, ocr_text: str) -> DocumentMetadataSchema:
        raise ValueError("empty vision response")

    monkeypatch.setattr(service, "_select_vision_model", fake_select_vision_model)
    monkeypatch.setattr(service, "_generate_with_vision_model", fake_generate_with_vision_model)

    caplog.set_level("WARNING")
    result = asyncio.run(service.generate_image_metadata(str(image_path), "OCR文字"))

    assert result.used_fallback is True
    assert "image description fallback used: reason=empty vision response" in caplog.text
    assert "メタデータの自動生成に失敗しました。" not in result.metadata.summary
