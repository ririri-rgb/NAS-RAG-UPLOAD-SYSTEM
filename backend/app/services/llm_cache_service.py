# -*- coding: utf-8 -*-
"""
LLMCacheService - LLM応答キャッシュサービス

AI設計書 §16 準拠:
- キー: SHA256(prompt + task_type + model_name + temperature)
- hit時はLLM呼び出しスキップ
- miss時のみLLM実行→結果をDB保存
- TTLなし（モデル変更時は手動無効化）
"""

import hashlib
import json
import logging
from typing import Optional

from sqlalchemy.orm import Session

from app.models.llm_cache import LLMCache

logger = logging.getLogger(__name__)


class LLMCacheService:
    """LLM応答キャッシュの読み書きを担当するサービス

    同一プロンプト・同一パラメータに対するLLM推論結果を
    llm_cacheテーブルにキャッシュし、重複した推論コストを削減します。
    """

    @staticmethod
    def generate_cache_key(
        prompt: str,
        task_type: str,
        model_name: str,
        temperature: float,
    ) -> str:
        """キャッシュキーを生成する。

        AI設計書 §16: SHA256(prompt + task_type + model_name + temperature)

        Args:
            prompt: LLMに渡すプロンプト全文
            task_type: タスク種別（例: metadata_generation, filename_generation）
            model_name: 使用モデル名（例: qwen3:14b）
            temperature: 生成温度

        Returns:
            SHA256ハッシュ文字列（64文字の16進数）
        """
        key_source = f"{prompt}|{task_type}|{model_name}|{temperature}"
        return hashlib.sha256(key_source.encode("utf-8")).hexdigest()

    def get(self, db: Session, cache_key: str) -> Optional[str]:
        """キャッシュからレスポンスを取得する。

        Args:
            db: データベースセッション
            cache_key: SHA256キャッシュキー

        Returns:
            キャッシュヒット時はレスポンス文字列、ミス時はNone
        """
        entry = db.query(LLMCache).filter(
            LLMCache.prompt_hash == cache_key
        ).first()

        if entry:
            logger.info(f"キャッシュヒット: task_type={entry.task_type}, key={cache_key[:16]}...")
            return entry.response

        logger.debug(f"キャッシュミス: key={cache_key[:16]}...")
        return None

    def put(
        self,
        db: Session,
        cache_key: str,
        task_type: str,
        response: str,
    ) -> LLMCache:
        """キャッシュにレスポンスを保存する。

        Args:
            db: データベースセッション
            cache_key: SHA256キャッシュキー
            task_type: タスク種別
            response: LLMからのレスポンス文字列

        Returns:
            作成されたLLMCacheオブジェクト
        """
        entry = LLMCache(
            prompt_hash=cache_key,
            task_type=task_type,
            response=response,
        )
        db.add(entry)
        db.flush()
        logger.info(f"キャッシュ保存: task_type={task_type}, key={cache_key[:16]}...")
        return entry

    def invalidate_by_model(self, db: Session, model_name: str) -> int:
        """特定モデルのキャッシュを無効化（削除）する。

        モデル変更時に古いキャッシュを一括削除します。
        キャッシュキーにmodel_nameが含まれるため、
        異なるモデルのキャッシュは自然に分離されます。

        ※ 現在のテーブル構造ではmodel_nameカラムが存在しないため、
           全キャッシュ削除として実装します。

        Args:
            db: データベースセッション
            model_name: 対象モデル名

        Returns:
            削除されたレコード数
        """
        count = db.query(LLMCache).delete()
        logger.info(f"キャッシュ無効化: model={model_name}, 削除数={count}")
        return count
