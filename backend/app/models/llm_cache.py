# -*- coding: utf-8 -*-
"""
LLM応答キャッシュモデル定義モジュール

LLM（大規模言語モデル）への問い合わせ結果をキャッシュするモデルを定義します。
同一のプロンプト（入力テキスト）に対する応答を再利用することで、
API呼び出しのコスト削減とレスポンス速度の向上を実現します。

キャッシュのキーはプロンプトのハッシュ値（SHA-256等）を使用し、
タスク種別ごとに管理します。

キャッシュの活用例:
- 同一文書の再解析時にLLM応答を再利用
- 類似プロンプトのキャッシュヒット率向上
- LLM APIコストの最適化

テーブル構成:
- llm_cache: LLM応答のキャッシュストア
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, String, Text
from sqlalchemy.dialects.postgresql import UUID

from app.db.base_class import Base


class LLMCache(Base):
    """
    LLM応答キャッシュモデル

    LLMへの問い合わせプロンプトのハッシュ値をキーとして、
    応答テキストをキャッシュします。

    prompt_hashにはプロンプトテキストのSHA-256ハッシュ値を格納します。
    同一ハッシュ値を持つレコードは1つだけ存在します（ユニーク制約）。

    task_typeにより、同じプロンプトでもタスク種別が異なれば
    別のキャッシュエントリとして管理することも可能です。
    ただし、現在のユニーク制約はprompt_hashのみに設定されています。

    Attributes:
        cache_id: キャッシュエントリの一意識別子（UUID v4、自動生成）
        prompt_hash: プロンプトテキストのSHA-256ハッシュ値（ユニーク制約）
        task_type: タスクの種別（例: 'tag_generation', 'summarization'）
        response: LLMからの応答テキスト
        created_at: キャッシュ作成日時
    """

    __tablename__ = "llm_cache"

    cache_id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="キャッシュエントリの一意識別子（UUID v4）",
    )
    prompt_hash = Column(
        Text,
        unique=True,
        nullable=False,
        index=True,
        comment="プロンプトテキストのSHA-256ハッシュ値",
    )
    task_type = Column(
        String(50),
        nullable=False,
        comment="タスクの種別（例: tag_generation, summarization）",
    )
    response = Column(
        Text,
        nullable=True,
        comment="LLMからの応答テキスト",
    )
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        comment="キャッシュ作成日時",
    )

    def __repr__(self) -> str:
        return (
            f"<LLMCache(cache_id={self.cache_id}, "
            f"task_type={self.task_type}, "
            f"prompt_hash={self.prompt_hash[:16]}...)>"
        )
