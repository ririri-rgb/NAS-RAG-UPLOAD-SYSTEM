# -*- coding: utf-8 -*-
"""画像ファイル向けメタデータ生成サービス。

画像はOCRテキストだけに依存せず、OllamaのVision対応候補モデルへ
base64画像を渡して内容説明を生成する。Visionが使えない場合でも
パイプラインは完了させるため、OCRまたは固定文言へフォールバックする。
"""

from __future__ import annotations

import base64
import logging
import re
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import AsyncIterator
from pathlib import Path

import httpx
from pydantic import ValidationError

from app.core.config import get_settings
from app.schemas.llm_schemas import DocumentMetadataSchema, EntitySchema

logger = logging.getLogger(__name__)


IMAGE_METADATA_PROMPT = """/no_think
あなたは画像内容を企業向け文書管理システム用に説明するVision AIです。
添付画像を観察し、画像の内容説明メタデータをJSONだけで出力してください。
Markdown、説明文、JSON以外の文字は出力しないでください。

## OCRで抽出された文字
__OCR_TEXT__

## 指示
画像そのものの視覚的内容とOCR文字の両方を参考に、内容説明を作成してください。
OCR文字が空、または画像内容と矛盾する場合は、画像として見えている内容を優先してください。

## 出力フォーマット
{
  "title": "画像の短いタイトル",
  "summary": "画像の内容説明。見えている内容だけを100〜300文字で説明する",
  "keywords": ["検索用キーワード1", "検索用キーワード2"],
  "entities": [{"name": "画像内に実際に見える固有表現", "entity_type": "person|organization|product|location|other"}],
  "department": "営業部|開発部|品質保証部|製造部|人事部|総務部|unknown",
  "document_type": "画像",
  "business_category": "品質管理|設備保全|顧客対応|研究開発|製造管理|安全管理|教育訓練|購買|unknown",
  "confidentiality": null,
  "project_names": [],
  "customer_names": [],
  "products_or_equipments": []
}

## 制約
- 見えていない情報は捏造しないでください
- 人物名、組織名、サービス名、製品名、場所名、画面内の文字を見つけた場合はentitiesに入れてください
- keywordsは検索用です。画像テーマ、業務語、技術語、物体名、状況を8〜15個まで抽出してください
- 不明な分類はunknownまたはnullにしてください
"""


@dataclass(frozen=True)
class ImageMetadataResult:
    metadata: DocumentMetadataSchema
    metadata_model: str
    vision_model: str | None
    used_fallback: bool


class ImageMetadataService:
    """画像用Visionモデル呼び出しとフォールバックを担当する。"""

    def __init__(self, client: httpx.AsyncClient | None = None):
        self.settings = get_settings()
        self._client = client

    async def generate_image_metadata(self, image_path: str, ocr_text: str = "") -> ImageMetadataResult:
        """画像本体をVisionモデルへ渡してメタデータを生成する。

        OCR結果は補助情報としてpromptに含める。Visionモデルが使えない、
        Ollama接続に失敗する、応答が空またはschema不一致の場合だけ
        fallbackを使う。
        """
        model = await self._select_vision_model()
        if model:
            logger.info(f"vision model selected: {model}")
            try:
                logger.info("image description generation start")
                metadata = await self._generate_with_vision_model(image_path, model, ocr_text)
                logger.info("image description generation complete")
                return ImageMetadataResult(
                    metadata=metadata,
                    metadata_model=model,
                    vision_model=model,
                    used_fallback=False,
                )
            except Exception as exc:
                logger.warning(f"image description fallback used: reason={exc}")
                return self._fallback_from_ocr(ocr_text)

        logger.warning("image description fallback used: reason=vision_model_not_installed")
        return self._fallback_from_ocr(ocr_text)

    async def generate_metadata(self, image_path: str, ocr_text: str = "") -> ImageMetadataResult:
        """後方互換用。新規コードは generate_image_metadata を使う。"""
        return await self.generate_image_metadata(image_path=image_path, ocr_text=ocr_text)

    async def _select_vision_model(self) -> str | None:
        installed_models = await self._list_installed_models()
        if not installed_models:
            return None

        candidates = [
            name.strip()
            for name in self.settings.OLLAMA_VISION_MODEL_CANDIDATES.split(",")
            if name.strip()
        ]
        for candidate in candidates:
            if candidate in installed_models:
                return candidate
        return None

    async def _list_installed_models(self) -> set[str]:
        try:
            async with self._client_context() as client:
                response = await client.get("/api/tags")
                response.raise_for_status()
                payload = response.json()
        except Exception as exc:
            logger.warning(f"Ollamaモデル一覧取得に失敗: {exc}")
            return set()

        return {
            item.get("name") or item.get("model", "")
            for item in payload.get("models", [])
            if item.get("name") or item.get("model")
        }

    async def _generate_with_vision_model(
        self,
        image_path: str,
        model: str,
        ocr_text: str,
    ) -> DocumentMetadataSchema:
        image_b64 = base64.b64encode(Path(image_path).read_bytes()).decode("ascii")
        prompt = IMAGE_METADATA_PROMPT.replace(
            "__OCR_TEXT__",
            ocr_text.strip() or "（OCR文字なし）",
        )
        payload = {
            "model": model,
            "prompt": prompt,
            "images": [image_b64],
            "stream": False,
            "format": DocumentMetadataSchema.model_json_schema(),
            "options": {
                "temperature": 0.2,
                "num_predict": 1200,
            },
        }

        async with self._client_context() as client:
            request_url = f"{str(client.base_url).rstrip('/')}/api/generate"
            logger.info(f"vision request url={request_url}")
            logger.info(f"vision request has_images={bool(payload['images'])}")
            response = await client.post("/api/generate", json=payload)
            logger.info(f"vision response status={response.status_code}")
            response.raise_for_status()
            data = response.json()

        raw_response = data.get("response", "")
        if not raw_response.strip():
            raise ValueError("empty vision response")

        try:
            metadata = DocumentMetadataSchema.model_validate_json(raw_response)
        except ValidationError as exc:
            logger.warning(f"Visionモデル応答の検証に失敗: {raw_response[:300]}")
            raise ValueError("response validation error") from exc

        return self._ensure_image_metadata(metadata)

    def _fallback_from_ocr(self, ocr_text: str) -> ImageMetadataResult:
        normalized_text = " ".join(ocr_text.split())
        if normalized_text:
            keywords = self._extract_keywords_from_ocr(normalized_text)
            summary = (
                "画像内のOCRテキストをもとに内容説明を生成しました。"
                f"検出テキスト: {normalized_text[:240]}"
            )
            metadata = DocumentMetadataSchema(
                title="画像ファイル",
                summary=summary,
                keywords=keywords,
                entities=self._extract_entities_from_ocr(normalized_text),
                department="unknown",
                document_type="画像",
                business_category="unknown",
                confidentiality=None,
                project_names=[],
                customer_names=[],
                products_or_equipments=[],
            )
            return ImageMetadataResult(
                metadata=metadata,
                metadata_model="ocr-fallback",
                vision_model=None,
                used_fallback=True,
            )

        metadata = DocumentMetadataSchema(
            title="画像ファイル",
            summary="この画像から文字情報は検出されませんでした。画像内容説明にはVision対応モデルが必要です。",
            keywords=["画像", "OCR未検出"],
            entities=[],
            department="unknown",
            document_type="画像",
            business_category="unknown",
            confidentiality=None,
            project_names=[],
            customer_names=[],
            products_or_equipments=[],
        )
        return ImageMetadataResult(
            metadata=metadata,
            metadata_model="static-fallback",
            vision_model=None,
            used_fallback=True,
        )

    def _ensure_image_metadata(self, metadata: DocumentMetadataSchema) -> DocumentMetadataSchema:
        metadata.document_type = "画像"
        if not metadata.department:
            metadata.department = "unknown"
        if not metadata.business_category:
            metadata.business_category = "unknown"
        if not metadata.keywords:
            metadata.keywords = ["画像"]
        if not metadata.title:
            metadata.title = "画像ファイル"
        return metadata

    def _extract_keywords_from_ocr(self, text: str) -> list[str]:
        candidates = re.findall(r"[A-Za-z0-9_./:-]{2,}|[\u3040-\u30ff\u3400-\u9fff]{2,}", text)
        seen: set[str] = set()
        keywords = ["画像", "OCR"]
        for word in candidates:
            if word not in seen and word not in keywords:
                seen.add(word)
                keywords.append(word)
            if len(keywords) >= 10:
                break
        return keywords

    def _extract_entities_from_ocr(self, text: str) -> list[EntitySchema]:
        entities: list[EntitySchema] = []
        for token in re.findall(r"[A-Z][A-Za-z0-9_.-]{2,}|[\u3400-\u9fff]{2,}(?:株式会社|社|部|課)", text):
            if all(entity.name != token for entity in entities):
                entities.append(EntitySchema(name=token, entity_type="other"))
            if len(entities) >= 8:
                break
        return entities

    @asynccontextmanager
    async def _client_context(self) -> AsyncIterator[httpx.AsyncClient]:
        if self._client is not None:
            yield self._client
            return

        async with httpx.AsyncClient(
            base_url=self.settings.OLLAMA_BASE_URL.rstrip("/"),
            timeout=getattr(self.settings, "LLM_TIMEOUT_IMAGE", 120.0),
        ) as client:
            yield client
