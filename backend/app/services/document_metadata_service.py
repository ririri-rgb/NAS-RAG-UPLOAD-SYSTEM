# -*- coding: utf-8 -*-
"""
DocumentMetadataService - 文書メタデータ一括生成サービス

Phase2-3 最重要コンポーネント。
文書テキスト（サンプリング抽出）をLLMで解析し、リッチメタデータを一括生成する。

生成対象:
- title: 文書タイトル
- summary: 要約（100〜300文字）
- keywords: 重要キーワード一覧
- entities: 型付き固有表現
- department: 担当部署（Enum制約）
- document_type: 文書種別（Enum制約）
- business_category: 業務カテゴリ（Enum制約）
- confidentiality: 機密区分（Enum制約）
- project_names: プロジェクト名（複数対応）
- customer_names: 顧客名（複数対応）
- products_or_equipments: 製品・設備名（複数対応）

入力戦略: 先頭2 + 中間2 + 末尾2チャンクをサンプリング
捏造禁止（厳格）
"""

import json
import logging
import re
from typing import Callable, List, Optional
from uuid import UUID

from app.core.config import get_settings
from app.schemas.llm_schemas import DocumentMetadataSchema
from app.services.llm_service import (
    LLMService,
    LLMTimeoutError,
    LLMValidationError,
    LLMServiceError,
)
from app.services.llm_cache_service import LLMCacheService

logger = logging.getLogger(__name__)

# メタデータ生成プロンプトテンプレート
METADATA_PROMPT_TEMPLATE = """/no_think
あなたは企業向け文書分析AIです。
以下の文書テキストを分析し、メタデータをJSON形式で出力してください。
JSONオブジェクト以外の文字、説明、Markdownは出力しないでください。

## 出力フォーマット（JSON）
{{
  "title": "文書の適切なタイトル",
  "summary": "100〜300文字の要約",
  "keywords": ["キーワード1", "キーワード2", ...],
  "entities": [
    {{"name": "固有表現名", "entity_type": "種別"}}
  ],
  "department": "担当部署",
  "document_type": "文書種別",
  "business_category": "業務カテゴリ",
  "confidentiality": "機密区分",
  "project_names": ["プロジェクト名1", ...],
  "customer_names": ["顧客名1", ...],
  "products_or_equipments": ["製品名1", "設備名1", ...]
}}

## entity_type の許可値
customer, department, project, product, equipment, person, organization, location, other

## department の許可値
営業部, 開発部, 品質保証部, 製造部, 人事部, 総務部, unknown

## document_type の許可値
報告書, 議事録, 提案書, 仕様書, 設計書, 手順書, 契約書, 見積書, 請求書, マニュアル, 稟議書, 調査資料, unknown

## business_category の許可値
品質管理, 設備保全, 顧客対応, 研究開発, 製造管理, 安全管理, 教育訓練, 購買, unknown

## confidentiality の許可値
公開, 社内限定, 部門限定, 機密, 極秘

## 重要な制約
- 文書に記載のない情報は絶対に捏造しないでください
- 不明な分類項目は "unknown" または null としてください
- 機密区分が判断できない場合は null としてください
- summaryは100〜300文字で簡潔に記述してください
- 顧客名・プロジェクト名・製品名が複数ある場合はすべてリストに含めてください
- entities は固有表現です。人物名、組織名、部署名、顧客名、サービス名、製品名、設備名、場所名、案件名を文書中の表記どおり抽出してください
- entities は文書中に十分な候補がある場合は最低8個、可能なら10〜20個抽出してください
- keywords は検索用キーワードです。文書テーマ、技術語、業務語、制度名、工程名、重要な名詞句を抽出してください
- keywords は文書中に十分な候補がある場合は最低8個、可能なら10〜15個抽出してください
- entity と keyword を混同しないでください。固有名詞は entities、検索で使う概念語・テーマ語は keywords を優先してください
- ただし候補が文書に存在しない場合は、数合わせのために作らないでください

## 文書テキスト
<document>
{text}
</document>
"""

EXCEL_METADATA_PROMPT_TEMPLATE = """/no_think
あなたは企業向け文書分析AIです。
以下はExcel表データから抽出したテキストです。
表の列名、シート名、主要な項目名、顧客名、製品名、日付、金額や数量などの代表値から内容を判断し、
メタデータをJSON形式で出力してください。
JSONオブジェクト以外の文字、説明、Markdownは出力しないでください。

## 出力フォーマット（JSON）
{{
  "title": "Excel表の内容が分かるタイトル",
  "summary": "100〜300文字の要約。どのシートに何の表があるか、主要な列や値の傾向を説明する",
  "keywords": ["キーワード1", "キーワード2", ...],
  "entities": [
    {{"name": "固有表現名", "entity_type": "種別"}}
  ],
  "department": "担当部署",
  "document_type": "文書種別",
  "business_category": "業務カテゴリ",
  "confidentiality": "機密区分",
  "project_names": ["プロジェクト名1", ...],
  "customer_names": ["顧客名1", ...],
  "products_or_equipments": ["製品名1", "設備名1", ...]
}}

## entity_type の許可値
customer, department, project, product, equipment, person, organization, location, other

## department の許可値
営業部, 開発部, 品質保証部, 製造部, 人事部, 総務部, unknown

## document_type の許可値
報告書, 議事録, 提案書, 仕様書, 設計書, 手順書, 契約書, 見積書, 請求書, マニュアル, 稟議書, 調査資料, unknown

## business_category の許可値
品質管理, 設備保全, 顧客対応, 研究開発, 製造管理, 安全管理, 教育訓練, 購買, unknown

## confidentiality の許可値
公開, 社内限定, 部門限定, 機密, 極秘

## Excel解析の重要な制約
- シート名と列名を強く参考にしてください
- 顧客名、製品名、プロジェクト名、部署名、日付、金額、数量があれば要約に反映してください
- 表にない情報は絶対に捏造しないでください
- 不明な分類項目は "unknown" または null としてください
- 十分な情報がある場合、keywordsは8〜15個、entitiesは8〜20個を目安に抽出してください
- 情報が少ない場合でも title に "解析不可" を使わず、抽出できた範囲のタイトルにしてください

## Excel抽出テキスト
<document>
{text}
</document>
"""


class DocumentMetadataService:
    """文書メタデータ一括生成サービス

    AI設計書 §2, §7, §9 準拠。
    文書テキストからリッチメタデータを生成し、
    検索・RAG・将来のAgentic RAG拡張の基盤とする。
    """

    METADATA_VERSION = "v1"
    MAX_INPUT_CHARS = 4000
    XLSX_METADATA_MAX_CHARS = 6000
    XLSX_SHEET_MAX_ROWS = 30
    XLSX_MAX_SHEETS = 5
    XLSX_LLM_MAX_RETRIES = 1

    def __init__(
        self,
        llm_service: Optional[LLMService] = None,
        db_session_factory: Optional[Callable] = None,
    ):
        settings = get_settings()
        self.llm_service = llm_service or LLMService()
        self.xlsx_llm_service = llm_service or LLMService(
            read_timeout=getattr(settings, "LLM_TIMEOUT_XLSX", 90.0),
            max_retries=self.XLSX_LLM_MAX_RETRIES,
        )
        self._db_session_factory = db_session_factory
        self._cache_service = LLMCacheService()

    def sample_chunks(self, chunks: List[str]) -> str:
        """チャンクリストから先頭・中間・末尾をサンプリングして結合する。

        phase_2_3_plan_v5: 先頭2 + 中間2 + 末尾2チャンクを抽出し、
        上限4000文字程度に収めてLLMに渡す。

        Args:
            chunks: チャンクテキストのリスト

        Returns:
            サンプリング・結合されたテキスト
        """
        if not chunks:
            return ""

        n = len(chunks)
        if n <= 6:
            # 6チャンク以下ならすべて使用
            selected = chunks
        else:
            # 先頭2 + 中間2 + 末尾2
            mid = n // 2
            selected = (
                chunks[:2]
                + chunks[mid - 1 : mid + 1]
                + chunks[-2:]
            )

        combined = "\n\n---\n\n".join(selected)

        # 上限文字数で切り捨て
        if len(combined) > self.MAX_INPUT_CHARS:
            combined = combined[: self.MAX_INPUT_CHARS]

        return combined

    async def generate_metadata(
        self, chunks: List[str]
    ) -> DocumentMetadataSchema:
        """文書メタデータを一括生成する。

        AI設計書 §16: キャッシュ経由でLLM呼び出しを行う。
        cache hit時はLLMスキップ、miss時のみLLM実行→cache保存。

        Args:
            chunks: 文書のチャンクテキストリスト

        Returns:
            DocumentMetadataSchema（metadata_version付与済み）
        """
        joined_text = "\n\n---\n\n".join(chunks)
        is_excel_document = self._looks_like_excel_text(joined_text)
        sampled_text = (
            self.sample_excel_text(joined_text)
            if is_excel_document
            else self.sample_chunks(chunks)
        )

        if not sampled_text.strip():
            logger.warning("入力テキストが空です。デフォルトメタデータを返却します。")
            return self._default_metadata()

        is_excel_text = is_excel_document or self._looks_like_excel_text(sampled_text)

        if self._is_insufficient_excel_text(sampled_text):
            logger.warning("Excel抽出テキストが不足しています。Excel用フォールバックメタデータを返却します。")
            logger.info("xlsx fallback metadata created")
            return self._insufficient_excel_metadata()

        prompt = self._build_prompt(sampled_text)
        llm_service = self.xlsx_llm_service if is_excel_text else self.llm_service

        # --- キャッシュ確認 ---
        cache_key = LLMCacheService.generate_cache_key(
            prompt, "metadata_generation",
            llm_service.model, 0.3,
        )
        if self._db_session_factory:
            with self._db_session_factory() as db:
                cached = self._cache_service.get(db, cache_key)
                if cached:
                    try:
                        return DocumentMetadataSchema.model_validate_json(cached)
                    except Exception:
                        logger.warning("キャッシュ値のパースに失敗。LLM再実行します。")

        # --- LLM呼び出し ---
        try:
            metadata = await llm_service.generate(
                prompt=prompt,
                temperature=0.3,
                response_model=DocumentMetadataSchema,
            )

            # --- キャッシュ保存 ---
            if self._db_session_factory:
                try:
                    with self._db_session_factory() as db:
                        self._cache_service.put(
                            db, cache_key, "metadata_generation",
                            metadata.model_dump_json(),
                        )
                        db.commit()
                except Exception as cache_err:
                    logger.warning(f"キャッシュ保存失敗（続行）: {cache_err}")

            logger.info(
                f"メタデータ生成成功: title={metadata.title[:30]}..., "
                f"keywords={len(metadata.keywords)}件, "
                f"entities={len(metadata.entities)}件"
            )
            return metadata

        except LLMTimeoutError as e:
            self._log_metadata_generation_failure(
                error=e,
                llm_service=llm_service,
                prompt=prompt,
                validation_error=None,
            )
            if is_excel_text:
                logger.warning("xlsx metadata generation timeout")
                logger.info("xlsx fallback metadata created")
                return self._excel_text_fallback_metadata(sampled_text)
            return self._text_fallback_metadata(sampled_text)

        except LLMValidationError as e:
            self._log_metadata_generation_failure(
                error=e,
                llm_service=llm_service,
                prompt=prompt,
                validation_error=getattr(e, "validation_error", str(e)),
            )
            if is_excel_text:
                logger.info("xlsx fallback metadata created")
                return self._excel_text_fallback_metadata(sampled_text)
            return self._text_fallback_metadata(sampled_text)

        except LLMServiceError as e:
            self._log_metadata_generation_failure(
                error=e,
                llm_service=llm_service,
                prompt=prompt,
                validation_error=None,
            )
            if is_excel_text:
                logger.info("xlsx fallback metadata created")
                return self._excel_text_fallback_metadata(sampled_text)
            return self._text_fallback_metadata(sampled_text)

    def _default_metadata(self) -> DocumentMetadataSchema:
        """フォールバック用のデフォルトメタデータを生成する。"""
        return self._text_fallback_metadata("")

    def _log_metadata_generation_failure(
        self,
        *,
        error: Exception,
        llm_service: LLMService,
        prompt: str,
        validation_error: str | None,
    ) -> None:
        response_body = getattr(error, "response_body", None)
        response_status = getattr(error, "response_status", None)
        logger.error(
            "metadata generation failed "
            f"model={getattr(llm_service, 'model', 'unknown')} "
            f"prompt_len={len(prompt)} "
            f"response_status={response_status if response_status is not None else 'unknown'} "
            f"response_body_preview={self._preview(response_body)} "
            f"validation_error={self._preview(validation_error)} "
            "fallback_used=true"
        )

    def _text_fallback_metadata(
        self,
        text: str,
        *,
        suggested_filename: str | None = None,
    ) -> DocumentMetadataSchema:
        """LLMなしで抽出テキストから表示可能な最低限のmetadataを作る。"""
        cleaned = self._clean_plain_text(text)
        title = self._title_from_suggested_filename(suggested_filename)
        if not title:
            title = self._title_from_text(cleaned)
        if not title:
            title = "抽出文書"

        keywords = self._extract_fallback_keywords(cleaned)
        entities = [
            {"name": value, "entity_type": "other"}
            for value in self._extract_fallback_entities(cleaned)
        ]

        if cleaned:
            topic_part = f"「{title}」" if title != "抽出文書" else "この文書"
            keyword_part = "、".join(keywords[:5])
            if keyword_part:
                summary = (
                    f"{topic_part}は、抽出された本文から判断すると、"
                    f"{keyword_part}に関する資料です。"
                    f"本文の先頭には「{cleaned[:120]}」が含まれています。"
                )
            else:
                summary = (
                    f"{topic_part}には、抽出テキストの先頭部分として"
                    f"「{cleaned[:160]}」が含まれています。"
                )
        else:
            summary = "この文書から十分なテキスト情報を抽出できませんでしたが、ファイル登録処理は完了しています。"

        summary = self._remove_failure_summary(summary)

        return DocumentMetadataSchema(
            title=title,
            summary=summary,
            keywords=keywords,
            entities=entities,
            department="unknown",
            document_type="調査資料",
            business_category="unknown",
            confidentiality=None,
            project_names=[],
            customer_names=[],
            products_or_equipments=[],
        )

    def enhance_fallback_with_filename(
        self,
        metadata: DocumentMetadataSchema,
        *,
        suggested_filename: str | None,
        text: str,
    ) -> DocumentMetadataSchema:
        """ファイル名生成後にfallback metadataをより自然なtitle/summaryへ補強する。"""
        if not self._is_failure_or_generic_metadata(metadata):
            return metadata
        return self._text_fallback_metadata(
            text,
            suggested_filename=suggested_filename,
        )

    def _build_prompt(self, sampled_text: str) -> str:
        if self._looks_like_excel_text(sampled_text):
            logger.info("Excel metadata prompt selected")
            return EXCEL_METADATA_PROMPT_TEMPLATE.format(text=sampled_text)
        return METADATA_PROMPT_TEMPLATE.format(text=sampled_text)

    def sample_excel_text(self, text: str) -> str:
        """XLSX抽出テキストをmetadata生成用にシート・列・先頭行中心へ圧縮する。"""
        if not text:
            return ""

        original_chars = len(text)
        result_lines: list[str] = []
        sheet_count = 0
        rows_in_current_sheet = 0
        include_current_sheet = False

        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped == "---":
                continue

            if stripped.startswith("# Sheet:"):
                sheet_count += 1
                include_current_sheet = sheet_count <= self.XLSX_MAX_SHEETS
                rows_in_current_sheet = 0
                if include_current_sheet:
                    if result_lines:
                        result_lines.append("")
                    result_lines.append(stripped)
                continue

            if not include_current_sheet:
                continue

            if stripped.startswith("|"):
                if rows_in_current_sheet >= self.XLSX_SHEET_MAX_ROWS:
                    continue
                rows_in_current_sheet += 1
                result_lines.append(stripped)
                continue

            result_lines.append(stripped)

        sampled = "\n".join(result_lines).strip()
        if len(sampled) > self.XLSX_METADATA_MAX_CHARS:
            sampled = sampled[: self.XLSX_METADATA_MAX_CHARS].rstrip()

        if len(sampled) < original_chars:
            logger.info(
                f"xlsx metadata input truncated: original_chars={original_chars}, "
                f"used_chars={len(sampled)}"
            )

        return sampled

    @staticmethod
    def _looks_like_excel_text(text: str) -> bool:
        return "# Sheet:" in text or ("| " in text and " |" in text)

    @staticmethod
    def _is_insufficient_excel_text(text: str) -> bool:
        return "Excelファイルから十分なテキスト情報を抽出できませんでした。" in text

    @staticmethod
    def _preview(value: object, limit: int = 500) -> str:
        if value is None:
            return "none"
        text = str(value).replace("\n", "\\n")
        return text[:limit]

    @staticmethod
    def _clean_plain_text(text: str) -> str:
        text = re.sub(r"---+", " ", text or "")
        text = re.sub(r"\s+", " ", text).strip()
        return text

    @staticmethod
    def _remove_failure_summary(text: str) -> str:
        return text.replace("メタデータの自動生成に失敗しました。", "").replace(
            "メタデータの自動生成に失敗しました",
            "",
        ).strip()

    def _is_failure_or_generic_metadata(self, metadata: DocumentMetadataSchema) -> bool:
        if "メタデータの自動生成に失敗しました" in (metadata.summary or ""):
            return True
        return metadata.title in {"解析不可", "抽出文書"} and metadata.document_type in {None, "調査資料"}

    @staticmethod
    def _title_from_suggested_filename(suggested_filename: str | None) -> str:
        if not suggested_filename:
            return ""
        title = re.sub(r"\.[^.]+$", "", suggested_filename)
        title = re.sub(r"(^|_)\d{8}($|_)", "_", title)
        title = re.sub(r"(^|_)\d{4}[-年]\d{1,2}[-月]\d{1,2}日?($|_)", "_", title)
        title = re.sub(r"[_\s]+", " ", title).strip(" _-")
        return title[:80]

    @staticmethod
    def _title_from_text(text: str) -> str:
        if not text:
            return ""
        first_line = re.split(r"[。．\n]", text, maxsplit=1)[0].strip()
        first_line = re.sub(r"^[#\-\s|]+", "", first_line)
        return first_line[:60].strip()

    @staticmethod
    def _extract_fallback_keywords(text: str) -> list[str]:
        candidates = re.findall(r"[A-Za-z][A-Za-z0-9_\-]{2,}|[一-龥ァ-ヶー]{2,}", text)
        stop_words = {
            "この", "その", "ため", "こと", "もの", "よう", "など", "及び", "また",
            "について", "あります", "します", "です", "ます", "文書", "資料",
        }
        result: list[str] = []
        seen: set[str] = set()
        for word in candidates:
            normalized = word.strip()
            if normalized in stop_words or len(normalized) < 2:
                continue
            if normalized not in seen:
                seen.add(normalized)
                result.append(normalized)
            if len(result) >= 12:
                break
        return result

    @staticmethod
    def _extract_fallback_entities(text: str) -> list[str]:
        patterns = [
            r"[A-Z][A-Za-z0-9&.\- ]+(?:Inc|Corp|Corporation|Co|Ltd|LLC)",
            r"[一-龥ァ-ヶーA-Za-z0-9]+(?:株式会社|有限会社|合同会社|大学|病院|銀行|部|課|プロジェクト|サービス)",
            r"(?:株式会社|有限会社|合同会社)[一-龥ァ-ヶーA-Za-z0-9]+",
        ]
        values: list[str] = []
        for pattern in patterns:
            values.extend(match.strip() for match in re.findall(pattern, text))
        return DocumentMetadataService._unique_non_empty(values)[:12]

    def _insufficient_excel_metadata(self) -> DocumentMetadataSchema:
        return DocumentMetadataSchema(
            title="Excelファイル",
            summary="Excelファイルから十分なテキスト情報を抽出できませんでした。",
            keywords=["Excel", "表計算", "抽出不足"],
            entities=[],
            department="unknown",
            document_type="調査資料",
            business_category="unknown",
            confidentiality=None,
            project_names=[],
            customer_names=[],
            products_or_equipments=[],
        )

    def _excel_text_fallback_metadata(self, text: str) -> DocumentMetadataSchema:
        """LLM失敗時でもExcel抽出結果から最低限の実メタデータを作る。"""
        sheet_names = re.findall(r"^# Sheet:\s*(.+)$", text, flags=re.MULTILINE)
        headers: list[str] = []
        customer_names: list[str] = []
        project_names: list[str] = []
        products_or_equipments: list[str] = []
        entities: list[dict[str, str]] = []
        current_headers: list[str] = []
        representative_values: list[str] = []

        for raw_line in text.splitlines():
            line = raw_line.strip()
            if line.startswith("# Sheet:"):
                current_headers = []
                continue
            if not line.startswith("|"):
                continue
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if not current_headers:
                current_headers = cells
                headers.extend(cell for cell in cells if cell)
                continue
            self._collect_excel_row_metadata(
                headers=current_headers,
                cells=cells,
                customer_names=customer_names,
                project_names=project_names,
                products_or_equipments=products_or_equipments,
                entities=entities,
            )
            representative_values.extend(
                cell for cell in cells if self._is_useful_excel_value(cell)
            )

        unique_headers = self._unique_non_empty(headers)[:12]
        unique_sheets = self._unique_non_empty(sheet_names)
        unique_customers = self._unique_non_empty(customer_names)[:10]
        unique_projects = self._unique_non_empty(project_names)[:10]
        unique_products = self._unique_non_empty(products_or_equipments)[:10]
        unique_entities = self._unique_entities(entities)[:20]
        unique_values = self._unique_non_empty(representative_values)[:10]
        title_base = unique_sheets[0] if unique_sheets else "Excel表データ"
        title = f"{title_base} Excel表"

        sheet_part = "、".join(unique_sheets[:5]) if unique_sheets else "名称不明のシート"
        header_part = "、".join(unique_headers[:8]) if unique_headers else "列情報"
        entity_part = ""
        if unique_customers or unique_products or unique_projects:
            entity_values = [*unique_customers[:3], *unique_products[:3], *unique_projects[:3]]
            entity_part = f" 代表値として{ '、'.join(entity_values) }が含まれます。"
        summary = (
            f"Excelファイルには「{sheet_part}」のシートが含まれ、"
            f"主な列項目として{header_part}が抽出されています。"
            f"{entity_part}"
            "LLM生成に失敗したため、抽出テキストから基本情報を構成しました。"
        )

        return DocumentMetadataSchema(
            title=title,
            summary=summary,
            keywords=self._unique_non_empty(["Excel", "表計算", *unique_sheets, *unique_headers, *unique_values])[:15],
            entities=unique_entities,
            department="unknown",
            document_type="調査資料",
            business_category="unknown",
            confidentiality=None,
            project_names=unique_projects,
            customer_names=unique_customers,
            products_or_equipments=unique_products,
        )

    def _collect_excel_row_metadata(
        self,
        *,
        headers: list[str],
        cells: list[str],
        customer_names: list[str],
        project_names: list[str],
        products_or_equipments: list[str],
        entities: list[dict[str, str]],
    ) -> None:
        for index, value in enumerate(cells):
            if not value:
                continue
            header = headers[index] if index < len(headers) else ""
            entity_type = self._excel_entity_type_from_header(header)
            if entity_type is None:
                continue
            if entity_type == "customer":
                customer_names.append(value)
            elif entity_type == "project":
                project_names.append(value)
            elif entity_type in {"product", "equipment"}:
                products_or_equipments.append(value)
            entities.append({"name": value, "entity_type": entity_type})

    @staticmethod
    def _excel_entity_type_from_header(header: str) -> str | None:
        if any(token in header for token in ["顧客", "取引先", "会社", "企業"]):
            return "customer"
        if any(token in header for token in ["プロジェクト", "案件", "計画"]):
            return "project"
        if any(token in header for token in ["製品", "商品", "品名", "サービス"]):
            return "product"
        if any(token in header for token in ["設備", "機器", "装置"]):
            return "equipment"
        if any(token in header for token in ["部署", "部門"]):
            return "department"
        if any(token in header for token in ["担当", "氏名", "名前", "人物"]):
            return "person"
        if any(token in header for token in ["場所", "拠点", "住所"]):
            return "location"
        return None

    @staticmethod
    def _is_useful_excel_value(value: str) -> bool:
        if not value:
            return False
        if re.fullmatch(r"[\d,.\-:/年月日 ]+", value):
            return False
        return len(value) >= 2

    @staticmethod
    def _unique_entities(values: list[dict[str, str]]) -> list[dict[str, str]]:
        result: list[dict[str, str]] = []
        seen: set[tuple[str, str]] = set()
        for value in values:
            name = value.get("name", "").strip()
            entity_type = value.get("entity_type", "").strip()
            key = (name, entity_type)
            if name and entity_type and key not in seen:
                seen.add(key)
                result.append({"name": name, "entity_type": entity_type})
        return result

    @staticmethod
    def _unique_non_empty(values: list[str]) -> list[str]:
        result: list[str] = []
        seen: set[str] = set()
        for value in values:
            normalized = value.strip()
            if normalized and normalized not in seen:
                seen.add(normalized)
                result.append(normalized)
        return result
