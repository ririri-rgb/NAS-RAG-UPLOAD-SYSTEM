# -*- coding: utf-8 -*-
"""
FilenameGenerationService - AIファイル名生成サービス

AI設計書 §8 準拠。
文書メタデータおよびテキスト内容から、人間が理解しやすく
システム管理に適したファイル名を推論・生成する。

制約:
- OS禁止文字（/、\\、:、*、?、"、<、>、|）を除去
- 30〜80文字以内
- 拡張子は元ファイルから継承
"""

import logging
import re
from typing import Callable, Optional

from app.schemas.llm_schemas import DocumentMetadataSchema, FilenameSchema
from app.services.llm_service import LLMService, LLMServiceError
from app.services.llm_cache_service import LLMCacheService

logger = logging.getLogger(__name__)

FILENAME_PROMPT_TEMPLATE = """/no_think
あなたは企業向け文書管理システムのファイル名生成AIです。
以下の文書メタデータと冒頭テキストを参考に、適切なファイル名を生成してください。
JSONオブジェクト以外の文字、説明、Markdownは出力しないでください。

## 制約
- ファイル名は30〜80文字以内（拡張子を除く）
- OS禁止文字（/、\\、:、*、?、"、<、>、|）を含めないでください
- 日本語を使用してください
- 日付が分かる場合のみ含めてください。不明な場合は空欄や記号で埋めないでください
- 顧客名やプロジェクト名がある場合は含めてください
- 空の要素をアンダースコアで埋めないでください
- 末尾に不要な "_" を付けないでください

## 文書メタデータ
- タイトル: {title}
- 文書種別: {document_type}
- 顧客名: {customer_names}
- プロジェクト名: {project_names}

## 文書冒頭テキスト
{head_text}

## 出力フォーマット（JSON）
{{"file_name": "生成されたファイル名"}}
"""

# OS禁止文字の正規表現パターン
_FORBIDDEN_CHARS = re.compile(r'[\\/:*?"<>|]')


class FilenameGenerationService:
    """AIファイル名生成サービス"""

    MIN_LENGTH = 30
    MAX_LENGTH = 80

    def __init__(
        self,
        llm_service: Optional[LLMService] = None,
        db_session_factory: Optional[Callable] = None,
    ):
        self.llm_service = llm_service or LLMService()
        self._db_session_factory = db_session_factory
        self._cache_service = LLMCacheService()

    async def generate_filename(
        self,
        metadata: DocumentMetadataSchema,
        head_text: str,
        original_extension: str = ".pdf",
    ) -> str:
        """メタデータとテキストからファイル名を生成する。

        AI設計書 §16: キャッシュ経由でLLM呼び出しを行う。

        Args:
            metadata: 生成済みの文書メタデータ
            head_text: 文書テキストの冒頭（500文字程度）
            original_extension: 元ファイルの拡張子

        Returns:
            生成されたファイル名（拡張子付き）
        """
        prompt = FILENAME_PROMPT_TEMPLATE.format(
            title=metadata.title,
            document_type=metadata.document_type or "不明",
            customer_names=", ".join(metadata.customer_names) if metadata.customer_names else "なし",
            project_names=", ".join(metadata.project_names) if metadata.project_names else "なし",
            head_text=head_text[:500],
        )

        # --- キャッシュ確認 ---
        cache_key = LLMCacheService.generate_cache_key(
            prompt, "filename_generation",
            self.llm_service.model, 0.3,
        )
        if self._db_session_factory:
            with self._db_session_factory() as db:
                cached = self._cache_service.get(db, cache_key)
                if cached:
                    try:
                        parsed = FilenameSchema.model_validate_json(cached)
                        filename = self._sanitize(parsed.file_name)
                        logger.info(f"ファイル名生成成功（キャッシュ）: {filename}")
                        return filename + original_extension
                    except Exception:
                        logger.warning("キャッシュ値のパースに失敗。LLM再実行します。")

        # --- LLM呼び出し ---
        try:
            result = await self.llm_service.generate(
                prompt=prompt,
                temperature=0.3,
                response_model=FilenameSchema,
            )

            # --- キャッシュ保存 ---
            if self._db_session_factory:
                try:
                    with self._db_session_factory() as db:
                        self._cache_service.put(
                            db, cache_key, "filename_generation",
                            result.model_dump_json(),
                        )
                        db.commit()
                except Exception as cache_err:
                    logger.warning(f"キャッシュ保存失敗（続行）: {cache_err}")

            filename = self._sanitize(result.file_name)
            logger.info(f"ファイル名生成成功: {filename}")
            return filename + original_extension

        except LLMServiceError as e:
            logger.error(f"ファイル名生成失敗。フォールバック適用: {e}")
            fallback = self._sanitize(metadata.title[:60] if metadata.title else "未設定")
            return fallback + original_extension

    def _sanitize(self, name: str) -> str:
        """ファイル名をサニタイズする。

        OS禁止文字や不自然な区切り文字を除去し、自然な長さに調整する。
        """
        # OS禁止文字を除去
        name = _FORBIDDEN_CHARS.sub("", name)
        # 前後の空白除去
        name = name.strip()
        # 拡張子が含まれている場合は除去（後で付与するため）
        for ext in [".pdf", ".docx", ".xlsx", ".pptx", ".txt"]:
            if name.lower().endswith(ext):
                name = name[: -len(ext)]
        # 空白・区切り文字を整理
        name = re.sub(r"\s+", " ", name).strip()
        name = re.sub(r"_+", "_", name)
        name = re.sub(r"(_\s*)+", "_", name)
        name = re.sub(r"(\s*_)+", "_", name)
        name = re.sub(r"[_\s]+$", "", name)
        name = re.sub(r"^[_\s]+", "", name)
        name = re.sub(r"_+([.。．、,，-])", r"\1", name)
        name = re.sub(r"([.。．、,，-])_+", r"\1", name)
        # 長さ調整
        if len(name) > self.MAX_LENGTH:
            name = name[: self.MAX_LENGTH].rstrip("_ ")
        return name or "未設定"
