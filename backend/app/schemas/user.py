# -*- coding: utf-8 -*-
"""
ユーザー関連スキーマ (User Schemas)

ユーザーの作成・更新・取得 API で使用するリクエスト・レスポンスの
データ構造を定義します。
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


# ---------------------------------------------------------------------------
# ユーザー作成リクエスト
# ---------------------------------------------------------------------------
class UserCreate(BaseModel):
    """
    ユーザー新規作成時のリクエストボディ

    管理者が新しいユーザーを登録する際に送信するデータです。
    - username: 表示名（ログイン名とは異なる）
    - email: ユニークなメールアドレス（ログインIDとして使用）
    - password: 平文パスワード（サーバー側でハッシュ化して保存）
    - role: ユーザー権限ロール。デフォルトは一般ユーザー "user"
    - department_id: 所属部門のID（任意）。テナント分離やアクセス制御に使用
    """

    username: str
    email: str
    password: str
    role: str = "user"  # デフォルトは一般ユーザー
    department_id: UUID | None = None  # 所属部門（任意）


# ---------------------------------------------------------------------------
# ユーザーレスポンス
# ---------------------------------------------------------------------------
class UserResponse(BaseModel):
    """
    ユーザー情報のレスポンスモデル

    一覧取得や詳細取得など、ユーザー情報を返却する際に使用します。
    SQLAlchemy モデルからの自動変換を可能にするため、
    model_config で from_attributes を有効化しています。
    - user_id: ユーザーの一意識別子（UUID）
    - username: 表示名
    - email: メールアドレス
    - role: 権限ロール（"admin" / "user"）
    - is_active: アカウントの有効/無効状態
    - department_id: 所属部門ID（NULL許容）
    - created_at: アカウント作成日時
    """

    user_id: UUID
    username: str | None
    email: str
    role: str
    is_active: bool
    department_id: UUID | None
    created_at: datetime | None

    # SQLAlchemy の ORM モデルインスタンスから直接変換するための設定
    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# ユーザー更新リクエスト
# ---------------------------------------------------------------------------
class UserUpdate(BaseModel):
    """
    ユーザー情報更新時のリクエストボディ

    部分更新 (PATCH的) をサポートするため、全フィールドを Optional にしています。
    送信されたフィールドのみ更新対象とし、None のフィールドは変更しません。
    - username: 新しい表示名
    - email: 新しいメールアドレス
    - role: 新しい権限ロール
    - is_active: アカウントの有効/無効切り替え
    - department_id: 新しい所属部門ID
    """

    username: str | None = None
    email: str | None = None
    role: str | None = None
    is_active: bool | None = None
    department_id: UUID | None = None
