# -*- coding: utf-8 -*-
"""
データベースベースモデル定義モジュール

SQLAlchemyの宣言的ベース（declarative_base）を再エクスポートし、
全てのORMモデルをインポートしてAlembicがテーブルの自動検出を行えるようにします。

重要:
    新しいモデルを追加した場合は、必ずこのファイルにインポート文を追加してください。
"""

# Base は base_class.py で定義 (循環import防止)
from app.db.base_class import Base  # noqa: F401

# ---------------------------------------------------------------------------
# 全モデルのインポート（Alembicのautogenerate用）
# ---------------------------------------------------------------------------
from app.models.user import (  # noqa: F401
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
)
from app.models.document import Document  # noqa: F401
from app.models.chunk import DocumentChunk  # noqa: F401
from app.models.tag import DynamicTag, StaticTag  # noqa: F401
from app.models.task import Task  # noqa: F401
from app.models.similarity_history import SimilarityHistory  # noqa: F401
from app.models.llm_cache import LLMCache  # noqa: F401
from app.models.document_embedding import DocumentEmbedding  # noqa: F401
