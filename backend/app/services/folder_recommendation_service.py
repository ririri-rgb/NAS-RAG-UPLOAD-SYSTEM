# -*- coding: utf-8 -*-
"""
FolderRecommendationService - AI保存先推薦理由生成サービス

AI設計書 §10 準拠。
Phase2-2のSimilarityServiceが算出したTop3推薦フォルダに対して、
なぜそのフォルダが推薦されたのかという理由をLLMで生成する。

制約:
- 1フォルダ = 1文（50文字以内）
- メタデータを根拠として推薦理由を生成
"""

import logging
from typing import Callable, List, Optional

from app.schemas.llm_schemas import (
    DocumentMetadataSchema,
    FolderRecommendationSchema,
    FolderReasonSchema,
)
from app.services.llm_service import LLMService, LLMServiceError
from app.services.llm_cache_service import LLMCacheService

logger = logging.getLogger(__name__)

FOLDER_REASON_PROMPT_TEMPLATE = """あなたは企業向け文書管理システムの保存先推薦AIです。
以下の文書メタデータと推薦フォルダの情報から、各フォルダが推薦される理由を生成してください。

## 制約
- 各フォルダの推薦理由は1文、50文字以内で簡潔に記述してください
- 文書内容やメタデータに基づいた具体的な理由を記述してください

## 文書メタデータ
- タイトル: {title}
- 文書種別: {document_type}
- 担当部署: {department}
- 業務カテゴリ: {business_category}
- 顧客名: {customer_names}
- プロジェクト名: {project_names}

## 推薦フォルダ一覧
{folder_list}

## 出力フォーマット（JSON）
{{
  "reasons": [
    {{"folder_path": "フォルダパス", "reason": "推薦理由"}}
  ]
}}
"""


class FolderRecommendationService:
    """AI保存先推薦理由生成サービス"""

    def __init__(
        self,
        llm_service: Optional[LLMService] = None,
        db_session_factory: Optional[Callable] = None,
    ):
        self.llm_service = llm_service or LLMService()
        self._db_session_factory = db_session_factory
        self._cache_service = LLMCacheService()

    async def generate_reasons(
        self,
        metadata: DocumentMetadataSchema,
        folder_paths: List[str],
    ) -> List[FolderReasonSchema]:
        """推薦フォルダの理由を生成する。

        AI設計書 §16: キャッシュ経由でLLM呼び出しを行う。

        Args:
            metadata: 生成済みの文書メタデータ
            folder_paths: 推薦フォルダパスのリスト（Top3）

        Returns:
            各フォルダの推薦理由リスト
        """
        if not folder_paths:
            logger.warning("推薦フォルダが空です。空リストを返却します。")
            return []

        folder_list = "\n".join([f"- {p}" for p in folder_paths])
        prompt = FOLDER_REASON_PROMPT_TEMPLATE.format(
            title=metadata.title,
            document_type=metadata.document_type or "不明",
            department=metadata.department or "不明",
            business_category=metadata.business_category or "不明",
            customer_names=", ".join(metadata.customer_names) if metadata.customer_names else "なし",
            project_names=", ".join(metadata.project_names) if metadata.project_names else "なし",
            folder_list=folder_list,
        )

        # --- キャッシュ確認 ---
        cache_key = LLMCacheService.generate_cache_key(
            prompt, "folder_recommendation",
            self.llm_service.model, 0.3,
        )
        if self._db_session_factory:
            with self._db_session_factory() as db:
                cached = self._cache_service.get(db, cache_key)
                if cached:
                    try:
                        parsed = FolderRecommendationSchema.model_validate_json(cached)
                        for r in parsed.reasons:
                            if len(r.reason) > 50:
                                r.reason = r.reason[:47] + "..."
                        logger.info(f"推薦理由生成成功（キャッシュ）: {len(parsed.reasons)}件")
                        return parsed.reasons
                    except Exception:
                        logger.warning("キャッシュ値のパースに失敗。LLM再実行します。")

        # --- LLM呼び出し ---
        try:
            result = await self.llm_service.generate(
                prompt=prompt,
                temperature=0.3,
                response_model=FolderRecommendationSchema,
            )

            # --- キャッシュ保存 ---
            if self._db_session_factory:
                try:
                    with self._db_session_factory() as db:
                        self._cache_service.put(
                            db, cache_key, "folder_recommendation",
                            result.model_dump_json(),
                        )
                        db.commit()
                except Exception as cache_err:
                    logger.warning(f"キャッシュ保存失敗（続行）: {cache_err}")

            # 理由を50文字以内に切り詰め
            for r in result.reasons:
                if len(r.reason) > 50:
                    r.reason = r.reason[:47] + "..."
            logger.info(f"推薦理由生成成功: {len(result.reasons)}件")
            return result.reasons

        except LLMServiceError as e:
            logger.error(f"推薦理由生成失敗。フォールバック適用: {e}")
            return [
                FolderReasonSchema(
                    folder_path=p, reason="類似文書の保存先として推薦"
                )
                for p in folder_paths
            ]
