# -*- coding: utf-8 -*-
"""
ユーザー・ロール・権限モデル定義モジュール

RBAC（Role-Based Access Control）を実現するためのモデル群を定義します。

テーブル構成:
- users: ユーザーの基本情報（メールアドレス、パスワードハッシュ等）
- roles: ロール（役割）定義（例: admin, editor, viewer）
- permissions: 権限定義（例: document:read, document:write）
- user_roles: ユーザーとロールの多対多中間テーブル
- role_permissions: ロールと権限の多対多中間テーブル

関連図:
    User ──< UserRole >── Role ──< RolePermission >── Permission
    （1人のユーザーは複数ロールを持ち、1ロールは複数権限を持つ）
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID

from app.db.base_class import Base


class User(Base):
    """
    ユーザーモデル

    システムにログインするユーザーの基本情報を格納します。
    認証にはメールアドレスとハッシュ化されたパスワードを使用します。

    Attributes:
        user_id: ユーザーの一意識別子（UUID v4、自動生成）
        username: ユーザーの表示名（任意）
        email: メールアドレス（ユニーク制約、ログインIDとして使用）
        hashed_password: bcryptでハッシュ化されたパスワード
        role: ユーザーの基本ロール文字列（簡易ロール用、デフォルト: 'user'）
        is_active: アカウントの有効/無効フラグ（デフォルト: True）
        department_id: 所属部署のID（将来の拡張用、nullable）
        created_at: レコード作成日時（データベースサーバー側で自動設定）
        updated_at: レコード更新日時（更新時に自動設定）
    """

    __tablename__ = "users"

    user_id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="ユーザーの一意識別子（UUID v4）",
    )
    username = Column(
        String(255),
        nullable=True,
        comment="ユーザーの表示名",
    )
    email = Column(
        String(255),
        unique=True,
        nullable=False,
        index=True,
        comment="メールアドレス（ログインIDとして使用）",
    )
    hashed_password = Column(
        String(255),
        nullable=False,
        comment="bcryptでハッシュ化されたパスワード",
    )
    role = Column(
        String(50),
        default="user",
        nullable=False,
        comment="基本ロール文字列（user / admin など）",
    )
    is_active = Column(
        Boolean,
        default=True,
        nullable=False,
        comment="アカウント有効フラグ（Falseで無効化）",
    )
    department_id = Column(
        UUID(as_uuid=True),
        nullable=True,
        comment="所属部署のID（将来の拡張用）",
    )
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        comment="レコード作成日時",
    )
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=True,
        comment="レコード更新日時",
    )

    def __repr__(self) -> str:
        return f"<User(user_id={self.user_id}, email={self.email})>"


class Role(Base):
    """
    ロール（役割）モデル

    システムで定義されるロールを格納します。
    例: admin（管理者）、editor（編集者）、viewer（閲覧者）

    Attributes:
        id: ロールの一意識別子（UUID v4、自動生成）
        name: ロール名（ユニーク制約、例: 'admin'）
        description: ロールの説明文（任意）
        created_at: レコード作成日時
    """

    __tablename__ = "roles"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="ロールの一意識別子（UUID v4）",
    )
    name = Column(
        String(100),
        unique=True,
        nullable=False,
        comment="ロール名（例: admin, editor, viewer）",
    )
    description = Column(
        String(500),
        nullable=True,
        comment="ロールの説明文",
    )
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        comment="レコード作成日時",
    )

    def __repr__(self) -> str:
        return f"<Role(id={self.id}, name={self.name})>"


class Permission(Base):
    """
    権限（パーミッション）モデル

    システムで定義される個別の権限を格納します。
    権限名は「リソース:操作」の形式で命名します。

    命名規則の例:
    - document:read（文書の閲覧）
    - document:write（文書の作成・編集）
    - document:delete（文書の削除）
    - user:manage（ユーザー管理）

    Attributes:
        id: 権限の一意識別子（UUID v4、自動生成）
        name: 権限名（ユニーク制約、例: 'document:read'）
        description: 権限の説明文（任意）
        created_at: レコード作成日時
    """

    __tablename__ = "permissions"

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="権限の一意識別子（UUID v4）",
    )
    name = Column(
        String(100),
        unique=True,
        nullable=False,
        comment="権限名（例: document:read, document:write）",
    )
    description = Column(
        String(500),
        nullable=True,
        comment="権限の説明文",
    )
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        comment="レコード作成日時",
    )

    def __repr__(self) -> str:
        return f"<Permission(id={self.id}, name={self.name})>"


class UserRole(Base):
    """
    ユーザー・ロール中間テーブルモデル

    ユーザーとロールの多対多リレーションを実現する中間テーブルです。
    同一ユーザーに同一ロールを重複して割り当てることはできません
    （ユニーク制約）。

    Attributes:
        id: レコードの一意識別子（UUID v4、自動生成）
        user_id: ユーザーID（usersテーブルへの外部キー）
        role_id: ロールID（rolesテーブルへの外部キー）
        created_at: レコード作成日時（ロール割当日時）
    """

    __tablename__ = "user_roles"

    # ユーザーIDとロールIDの組み合わせにユニーク制約を設定
    __table_args__ = (
        UniqueConstraint("user_id", "role_id", name="uq_user_roles_user_role"),
    )

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="レコードの一意識別子（UUID v4）",
    )
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.user_id"),
        nullable=False,
        comment="ユーザーID（usersテーブルへの外部キー）",
    )
    role_id = Column(
        UUID(as_uuid=True),
        ForeignKey("roles.id"),
        nullable=False,
        comment="ロールID（rolesテーブルへの外部キー）",
    )
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        comment="ロール割当日時",
    )

    def __repr__(self) -> str:
        return f"<UserRole(user_id={self.user_id}, role_id={self.role_id})>"


class RolePermission(Base):
    """
    ロール・権限中間テーブルモデル

    ロールと権限の多対多リレーションを実現する中間テーブルです。
    同一ロールに同一権限を重複して割り当てることはできません
    （ユニーク制約）。

    Attributes:
        id: レコードの一意識別子（UUID v4、自動生成）
        role_id: ロールID（rolesテーブルへの外部キー）
        permission_id: 権限ID（permissionsテーブルへの外部キー）
        created_at: レコード作成日時（権限割当日時）
    """

    __tablename__ = "role_permissions"

    # ロールIDと権限IDの組み合わせにユニーク制約を設定
    __table_args__ = (
        UniqueConstraint(
            "role_id", "permission_id", name="uq_role_permissions_role_perm"
        ),
    )

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        comment="レコードの一意識別子（UUID v4）",
    )
    role_id = Column(
        UUID(as_uuid=True),
        ForeignKey("roles.id"),
        nullable=False,
        comment="ロールID（rolesテーブルへの外部キー）",
    )
    permission_id = Column(
        UUID(as_uuid=True),
        ForeignKey("permissions.id"),
        nullable=False,
        comment="権限ID（permissionsテーブルへの外部キー）",
    )
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        comment="権限割当日時",
    )

    def __repr__(self) -> str:
        return (
            f"<RolePermission(role_id={self.role_id}, "
            f"permission_id={self.permission_id})>"
        )
