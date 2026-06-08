# -*- coding: utf-8 -*-
"""
Phase2-3 LLM/RAG サービスのユニットテスト

テスト対象:
- llm_schemas.py: Pydanticスキーマのバリデーション（Enum制約、型付きエンティティ等）
- llm_cache_service.py: キャッシュキー生成ロジック
- document_metadata_service.py: チャンクサンプリングロジック
- filename_generation_service.py: ファイル名サニタイズロジック

テスト方針:
- Ollama実機接続は行わず、純粋なロジックテストのみ
- LLMServiceはモック化
"""

import hashlib
import pytest
from pydantic import ValidationError

from app.schemas.llm_schemas import (
    EntitySchema,
    DocumentMetadataSchema,
    FilenameSchema,
    FolderReasonSchema,
    FolderRecommendationSchema,
)


# =========================================================================
# EntitySchema のテスト
# =========================================================================


class TestEntitySchema:
    """EntitySchema のEnum制約テスト"""

    def test_valid_entity_types(self) -> None:
        """許可されたentity_typeが正常にパースされることを確認。"""
        valid_types = [
            "customer", "department", "project", "product",
            "equipment", "person", "organization", "location", "other",
        ]
        for etype in valid_types:
            entity = EntitySchema(name="テスト", entity_type=etype)
            assert entity.entity_type == etype

    def test_invalid_entity_type_raises(self) -> None:
        """許可されていないentity_typeでValidationErrorが発生すること。"""
        with pytest.raises(ValidationError):
            EntitySchema(name="テスト", entity_type="invalid_type")

    def test_entity_type_case_sensitive(self) -> None:
        """entity_typeは大文字小文字を区別すること（'Customer'はNG）。"""
        with pytest.raises(ValidationError):
            EntitySchema(name="テスト", entity_type="Customer")


# =========================================================================
# DocumentMetadataSchema のテスト
# =========================================================================


class TestDocumentMetadataSchema:
    """DocumentMetadataSchema のバリデーションテスト"""

    def test_valid_full_metadata(self) -> None:
        """全フィールドが正常にパースされることを確認。"""
        data = {
            "title": "テスト文書",
            "summary": "テスト用の要約文です。" * 5,
            "keywords": ["品質", "テスト"],
            "entities": [
                {"name": "A社", "entity_type": "customer"},
                {"name": "設備X", "entity_type": "equipment"},
            ],
            "department": "品質保証部",
            "document_type": "報告書",
            "business_category": "品質管理",
            "confidentiality": "社内限定",
            "project_names": ["A計画", "B計画"],
            "customer_names": ["A社", "B社"],
            "products_or_equipments": ["設備X", "製品Y"],
        }
        schema = DocumentMetadataSchema(**data)
        assert schema.title == "テスト文書"
        assert len(schema.entities) == 2
        assert len(schema.customer_names) == 2
        assert len(schema.project_names) == 2

    def test_minimal_metadata(self) -> None:
        """必須フィールドのみで正常にパースされることを確認。"""
        data = {
            "title": "最小テスト",
            "summary": "最小限の要約",
        }
        schema = DocumentMetadataSchema(**data)
        assert schema.department is None
        assert schema.customer_names == []
        assert schema.project_names == []

    def test_department_unknown(self) -> None:
        """department='unknown' が正常に受け入れられること。"""
        schema = DocumentMetadataSchema(
            title="テスト", summary="要約", department="unknown"
        )
        assert schema.department == "unknown"

    def test_department_invalid_raises(self) -> None:
        """許可されていないdepartment値でValidationErrorが発生すること。"""
        with pytest.raises(ValidationError):
            DocumentMetadataSchema(
                title="テスト", summary="要約", department="人事"
            )

    def test_document_type_enum_all_valid(self) -> None:
        """全てのdocument_type許可値が受け入れられること。"""
        valid_types = [
            "報告書", "議事録", "提案書", "仕様書", "設計書", "手順書",
            "契約書", "見積書", "請求書", "マニュアル", "稟議書", "調査資料", "画像", "unknown",
        ]
        for dt in valid_types:
            schema = DocumentMetadataSchema(
                title="テスト", summary="要約", document_type=dt
            )
            assert schema.document_type == dt

    def test_business_category_invalid_raises(self) -> None:
        """許可されていないbusiness_categoryでValidationErrorが発生すること。"""
        with pytest.raises(ValidationError):
            DocumentMetadataSchema(
                title="テスト", summary="要約", business_category="経理"
            )

    def test_confidentiality_valid_values(self) -> None:
        """機密区分の全許可値が正常にパースされること。"""
        for c in ["公開", "社内限定", "部門限定", "機密", "極秘"]:
            schema = DocumentMetadataSchema(
                title="テスト", summary="要約", confidentiality=c
            )
            assert schema.confidentiality == c

    def test_confidentiality_null_allowed(self) -> None:
        """機密区分はnullが許可されること。"""
        schema = DocumentMetadataSchema(
            title="テスト", summary="要約", confidentiality=None
        )
        assert schema.confidentiality is None

    def test_multiple_customer_names(self) -> None:
        """複数顧客名が正常にリストとしてパースされること。"""
        schema = DocumentMetadataSchema(
            title="テスト",
            summary="要約",
            customer_names=["A社", "B社", "C社"],
        )
        assert len(schema.customer_names) == 3

    def test_multiple_products_or_equipments(self) -> None:
        """複数製品・設備名が正常にリストとしてパースされること。"""
        schema = DocumentMetadataSchema(
            title="テスト",
            summary="要約",
            products_or_equipments=["設備A", "設備B", "製品X"],
        )
        assert len(schema.products_or_equipments) == 3

    def test_multiple_project_names(self) -> None:
        """複数プロジェクト名が正常にリストとしてパースされること。"""
        schema = DocumentMetadataSchema(
            title="テスト",
            summary="要約",
            project_names=["A計画", "B計画"],
        )
        assert len(schema.project_names) == 2

    def test_entities_typed_parse(self) -> None:
        """型付きエンティティのネスト構造が正しくパースされること。"""
        data = {
            "title": "テスト",
            "summary": "要約",
            "entities": [
                {"name": "A社", "entity_type": "customer"},
                {"name": "開発部", "entity_type": "department"},
                {"name": "設備A", "entity_type": "equipment"},
            ],
        }
        schema = DocumentMetadataSchema(**data)
        assert len(schema.entities) == 3
        assert schema.entities[0].entity_type == "customer"
        assert schema.entities[1].entity_type == "department"
        assert schema.entities[2].entity_type == "equipment"

    def test_many_entities_and_keywords_allowed(self) -> None:
        """多めのエンティティ・キーワードが正常に保持されること。"""
        entities = [
            {"name": f"人物{i}", "entity_type": "person"}
            for i in range(1, 11)
        ]
        keywords = [
            "授業時間表", "専攻科", "教育課程", "品質管理", "設備保全",
            "温度監視", "エンジニアリングデザイン", "キャンパス計画",
            "担当教員", "単位数",
        ]
        schema = DocumentMetadataSchema(
            title="多件抽出テスト",
            summary="複数の固有表現と検索キーワードを含む文書です。",
            entities=entities,
            keywords=keywords,
        )
        assert len(schema.entities) == 10
        assert len(schema.keywords) == 10


# =========================================================================
# LLMCacheService キー生成テスト
# =========================================================================


class TestCacheKeyGeneration:
    """キャッシュキー生成ロジックのテスト"""

    def test_cache_key_deterministic(self) -> None:
        """同一入力に対して同一キーが生成されること。"""
        from app.services.llm_cache_service import LLMCacheService

        key1 = LLMCacheService.generate_cache_key(
            "test prompt", "metadata_generation", "qwen3:14b", 0.3
        )
        key2 = LLMCacheService.generate_cache_key(
            "test prompt", "metadata_generation", "qwen3:14b", 0.3
        )
        assert key1 == key2

    def test_cache_key_different_task_type(self) -> None:
        """タスク種別が異なれば異なるキーが生成されること。"""
        from app.services.llm_cache_service import LLMCacheService

        key1 = LLMCacheService.generate_cache_key(
            "test prompt", "metadata_generation", "qwen3:14b", 0.3
        )
        key2 = LLMCacheService.generate_cache_key(
            "test prompt", "filename_generation", "qwen3:14b", 0.3
        )
        assert key1 != key2

    def test_cache_key_different_model(self) -> None:
        """モデル名が異なれば異なるキーが生成されること。"""
        from app.services.llm_cache_service import LLMCacheService

        key1 = LLMCacheService.generate_cache_key(
            "test prompt", "metadata_generation", "qwen3:14b", 0.3
        )
        key2 = LLMCacheService.generate_cache_key(
            "test prompt", "metadata_generation", "qwen2.5:7b", 0.3
        )
        assert key1 != key2

    def test_cache_key_length(self) -> None:
        """SHA256ハッシュが64文字であること。"""
        from app.services.llm_cache_service import LLMCacheService

        key = LLMCacheService.generate_cache_key(
            "test", "test", "test", 0.0
        )
        assert len(key) == 64


class TestLLMServiceConfig:
    """LLMServiceのtimeout/retry設定テスト"""

    def test_custom_timeout_and_retries(self) -> None:
        from app.services.llm_service import LLMService

        service = LLMService(read_timeout=90.0, max_retries=1)

        assert service.read_timeout == 90.0
        assert service.max_retries == 1
        assert service.timeout.read == 90.0

    def test_normalize_json_response_removes_markdown_fence(self) -> None:
        from app.services.llm_service import LLMService

        raw = '```json\n{"title":"テスト","summary":"要約"}\n```'
        assert LLMService._normalize_json_response(raw) == '{"title":"テスト","summary":"要約"}'

    def test_document_metadata_defaults_repair_missing_fields(self) -> None:
        from app.services.llm_service import LLMService

        repaired = LLMService._apply_response_defaults(
            '{"keywords":["品質"],"entities":["A社"],"department":"不明部署"}',
            DocumentMetadataSchema,
        )
        metadata = DocumentMetadataSchema.model_validate_json(repaired)

        assert metadata.title == "抽出文書"
        assert metadata.summary
        assert metadata.department == "unknown"
        assert metadata.entities[0].name == "A社"
        assert metadata.entities[0].entity_type == "other"


# =========================================================================
# チャンクサンプリングロジックテスト
# =========================================================================


class TestChunkSampling:
    """DocumentMetadataServiceのサンプリングロジック"""

    def test_sample_few_chunks(self) -> None:
        """6チャンク以下ならすべて使用されること。"""
        from app.services.document_metadata_service import DocumentMetadataService

        service = DocumentMetadataService.__new__(DocumentMetadataService)
        service.MAX_INPUT_CHARS = 4000

        chunks = ["chunk1", "chunk2", "chunk3"]
        result = service.sample_chunks(chunks)
        assert "chunk1" in result
        assert "chunk2" in result
        assert "chunk3" in result

    def test_sample_many_chunks(self) -> None:
        """7チャンク以上なら先頭2+中間2+末尾2が選択されること。"""
        from app.services.document_metadata_service import DocumentMetadataService

        service = DocumentMetadataService.__new__(DocumentMetadataService)
        service.MAX_INPUT_CHARS = 40000

        chunks = [f"chunk_{i}" for i in range(10)]
        result = service.sample_chunks(chunks)
        # 先頭2
        assert "chunk_0" in result
        assert "chunk_1" in result
        # 末尾2
        assert "chunk_8" in result
        assert "chunk_9" in result

    def test_sample_empty(self) -> None:
        """空チャンクリストで空文字列が返ること。"""
        from app.services.document_metadata_service import DocumentMetadataService

        service = DocumentMetadataService.__new__(DocumentMetadataService)
        service.MAX_INPUT_CHARS = 4000

        result = service.sample_chunks([])
        assert result == ""

    def test_sample_truncates_long_text(self) -> None:
        """上限文字数で切り捨てられること。"""
        from app.services.document_metadata_service import DocumentMetadataService

        service = DocumentMetadataService.__new__(DocumentMetadataService)
        service.MAX_INPUT_CHARS = 100

        chunks = ["A" * 200]
        result = service.sample_chunks(chunks)
        assert len(result) <= 100

    def test_excel_prompt_selected_for_sheet_text(self) -> None:
        """Excel抽出テキストではExcel専用プロンプトが選ばれること。"""
        from app.services.document_metadata_service import DocumentMetadataService

        service = DocumentMetadataService.__new__(DocumentMetadataService)
        prompt = service._build_prompt(
            "# Sheet: 売上一覧\n"
            "| 日付 | 顧客名 | 商品名 | 金額 |\n"
            "| 2026-04-01 | A社 | 部品X | 120000 |"
        )

        assert "Excel表データから抽出したテキスト" in prompt
        assert "表の列名" in prompt
        assert "# Sheet: 売上一覧" in prompt

    def test_insufficient_excel_metadata_is_not_analysis_failed(self) -> None:
        """空Excel用fallbackでは解析不可タイトルにしないこと。"""
        from app.services.document_metadata_service import DocumentMetadataService

        service = DocumentMetadataService.__new__(DocumentMetadataService)
        metadata = service._insufficient_excel_metadata()

        assert metadata.title == "Excelファイル"
        assert metadata.summary == "Excelファイルから十分なテキスト情報を抽出できませんでした。"
        assert metadata.title != "解析不可"
        assert "Excel" in metadata.keywords

    def test_excel_text_fallback_uses_sheet_and_headers(self) -> None:
        """LLM失敗時のExcel fallbackがシート名・列名を実データとして使うこと。"""
        from app.services.document_metadata_service import DocumentMetadataService

        service = DocumentMetadataService.__new__(DocumentMetadataService)
        metadata = service._excel_text_fallback_metadata(
            "# Sheet: 売上一覧\n"
            "| 日付 | 顧客名 | 商品名 | 金額 |\n"
            "| 2026-04-01 | A社 | 部品X | 120000 |\n"
            "# Sheet: 集計\n"
            "| 月 | 売上合計 | 備考 |"
        )

        assert metadata.title == "売上一覧 Excel表"
        assert "売上一覧" in metadata.summary
        assert "顧客名" in metadata.summary
        assert metadata.title != "解析不可"
        assert "集計" in metadata.keywords

    def test_excel_text_fallback_extracts_row_entities(self) -> None:
        """Excel fallbackが顧客名・商品名などの代表値をmetadataに入れること。"""
        from app.services.document_metadata_service import DocumentMetadataService

        service = DocumentMetadataService.__new__(DocumentMetadataService)
        metadata = service._excel_text_fallback_metadata(
            "# Sheet: 売上一覧\n"
            "| 日付 | 顧客名 | 商品名 | 金額 |\n"
            "| 2026-04-01 | A社 | 部品X | 120000 |\n"
            "| 2026-04-02 | B社 | 部品Y | 90000 |"
        )

        assert metadata.customer_names == ["A社", "B社"]
        assert metadata.products_or_equipments == ["部品X", "部品Y"]
        assert {"name": "A社", "entity_type": "customer"} in [
            entity.model_dump() for entity in metadata.entities
        ]

    def test_sample_excel_text_truncates_rows_and_sheets(self, caplog: pytest.LogCaptureFixture) -> None:
        """Excel metadata入力がシート数・行数・文字数で圧縮されること。"""
        import logging

        from app.services.document_metadata_service import DocumentMetadataService

        caplog.set_level(logging.INFO)
        service = DocumentMetadataService.__new__(DocumentMetadataService)
        service.XLSX_METADATA_MAX_CHARS = 6000
        service.XLSX_SHEET_MAX_ROWS = 3
        service.XLSX_MAX_SHEETS = 2
        text = "\n".join(
            [
                "# Sheet: 売上一覧",
                "| 日付 | 顧客名 | 商品名 | 金額 |",
                *[f"| 2026-04-{day:02d} | A社 | 部品{day} | {day * 1000} |" for day in range(1, 20)],
                "# Sheet: 集計",
                "| 月 | 売上合計 | 備考 |",
                "| 4月 | 210000 | 目標達成 |",
                "# Sheet: 除外対象",
                "| 値 |",
                "| 含めない |",
            ]
        )

        result = service.sample_excel_text(text)

        assert "# Sheet: 売上一覧" in result
        assert "# Sheet: 集計" in result
        assert "# Sheet: 除外対象" not in result
        assert "部品4" not in result
        assert "xlsx metadata input truncated" in caplog.text

    def test_excel_timeout_uses_fallback_without_analysis_failed(self) -> None:
        """XLSX metadata生成timeout時は解析不可ではなくExcel fallbackを返すこと。"""
        import asyncio

        from app.services.document_metadata_service import DocumentMetadataService
        from app.services.llm_service import LLMTimeoutError

        class TimeoutLLM:
            model = "qwen3:14b"

            async def generate(self, **kwargs):
                raise LLMTimeoutError("timeout")

        service = DocumentMetadataService(llm_service=TimeoutLLM())
        metadata = asyncio.run(service.generate_metadata([
            "# Sheet: 売上一覧\n"
            "| 日付 | 顧客名 | 商品名 | 金額 |\n"
            "| 2026-04-01 | A社 | 部品X | 120000 |"
        ]))

        assert metadata.title == "売上一覧 Excel表"
        assert metadata.title != "解析不可"
        assert "メタデータの自動生成に失敗しました。" not in metadata.summary
        assert "A社" in metadata.customer_names

    def test_metadata_validation_failure_uses_text_fallback_and_logs_reason(
        self,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        """validation失敗時も失敗文言ではなく抽出テキスト由来summaryを返すこと。"""
        import asyncio
        import logging

        from app.services.document_metadata_service import DocumentMetadataService
        from app.services.llm_service import LLMValidationError

        class BrokenLLM:
            model = "qwen3:14b"

            async def generate(self, **kwargs):
                raise LLMValidationError(
                    "validation failed",
                    response_body="```json\n{\"title\":\"品質資料\"}\n```",
                    validation_error="summary field required",
                )

        caplog.set_level(logging.ERROR)
        service = DocumentMetadataService(llm_service=BrokenLLM())
        metadata = asyncio.run(service.generate_metadata([
            "品質管理月次レポート。A社向け製品Aの不具合件数、是正処置、再発防止策をまとめています。"
        ]))

        assert "メタデータの自動生成に失敗しました" not in metadata.summary
        assert "品質管理月次レポート" in metadata.summary
        assert metadata.title != "解析不可"
        assert "metadata generation failed" in caplog.text
        assert "model=qwen3:14b" in caplog.text
        assert "prompt_len=" in caplog.text
        assert "response_body_preview=" in caplog.text
        assert "validation_error=summary field required" in caplog.text
        assert "fallback_used=true" in caplog.text

    def test_fallback_metadata_can_use_suggested_filename(self) -> None:
        """推奨ファイル名が生成できた場合はfallback title/summaryに活用すること。"""
        from app.services.document_metadata_service import DocumentMetadataService

        service = DocumentMetadataService.__new__(DocumentMetadataService)
        metadata = service._text_fallback_metadata(
            "採用面接の評価観点、質問例、候補者対応をまとめた資料です。",
            suggested_filename="採用面接評価ガイド_20260501.pdf",
        )

        assert metadata.title == "採用面接評価ガイド"
        assert "採用面接評価ガイド" in metadata.summary
        assert "メタデータの自動生成に失敗しました" not in metadata.summary


# =========================================================================
# ファイル名サニタイズテスト
# =========================================================================


class TestFilenameSanitize:
    """FilenameGenerationServiceのサニタイズロジック"""

    def test_remove_forbidden_chars(self) -> None:
        """OS禁止文字が除去されること。"""
        from app.services.filename_generation_service import FilenameGenerationService

        service = FilenameGenerationService.__new__(FilenameGenerationService)
        result = service._sanitize('テスト/ファイル:名*前?"test"')
        assert "/" not in result
        assert ":" not in result
        assert "*" not in result
        assert "?" not in result
        assert '"' not in result

    def test_max_length_truncation(self) -> None:
        """80文字を超えるファイル名が切り詰められること。"""
        from app.services.filename_generation_service import FilenameGenerationService

        service = FilenameGenerationService.__new__(FilenameGenerationService)
        service.MAX_LENGTH = 80
        service.MIN_LENGTH = 30
        result = service._sanitize("あ" * 100)
        assert len(result) <= 80

    def test_short_name_is_not_padded(self) -> None:
        """短いファイル名でも不要なアンダースコアで埋めないこと。"""
        from app.services.filename_generation_service import FilenameGenerationService

        service = FilenameGenerationService.__new__(FilenameGenerationService)
        service.MAX_LENGTH = 80
        service.MIN_LENGTH = 30
        result = service._sanitize("短い名前")
        assert result == "短い名前"

    def test_extension_removal(self) -> None:
        """拡張子が含まれている場合に除去されること。"""
        from app.services.filename_generation_service import FilenameGenerationService

        service = FilenameGenerationService.__new__(FilenameGenerationService)
        service.MAX_LENGTH = 80
        service.MIN_LENGTH = 5
        result = service._sanitize("テストファイル名.pdf")
        assert not result.endswith(".pdf")

    def test_trailing_underscores_removed(self) -> None:
        """末尾の不要なアンダースコアが削除されること。"""
        from app.services.filename_generation_service import FilenameGenerationService

        service = FilenameGenerationService.__new__(FilenameGenerationService)
        service.MAX_LENGTH = 80
        service.MIN_LENGTH = 30
        result = service._sanitize("就活面接極意_兼頭竜矢さん直伝_20231015______")
        assert result == "就活面接極意_兼頭竜矢さん直伝_20231015"
        assert not result.endswith("_")

    def test_repeated_underscores_are_collapsed(self) -> None:
        """連続するアンダースコアが1つに圧縮されること。"""
        from app.services.filename_generation_service import FilenameGenerationService

        service = FilenameGenerationService.__new__(FilenameGenerationService)
        service.MAX_LENGTH = 80
        service.MIN_LENGTH = 30
        result = service._sanitize("就活面接極意______兼頭竜矢さん直伝______.pdf")
        assert result == "就活面接極意_兼頭竜矢さん直伝"
