# -*- coding: utf-8 -*-
"""
ユーザーリポジトリ (User Repository)

`users` テーブルに対する CRUD 操作をカプセル化するリポジトリクラスです。
サービス層から呼び出され、SQLAlchemy 2.x スタイルの select() 文を使用して
データベースアクセスを行います。

設計方針:
- Repository パターンに従い、DB操作ロジックをサービス層から分離
- SQLAlchemy 2.x の select() ベースのクエリを使用（旧 Query API は不使用）
- セッション管理は呼び出し元（サービス層 / Dependency Injection）に委譲
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User
from app.schemas.user import UserCreate, UserUpdate


class UserRepository:
    """
    ユーザーモデルに対する CRUD 操作を提供するリポジトリクラス

    全メソッドは静的メソッドとして実装し、
    呼び出し時に SQLAlchemy Session を受け取ります。
    """

    # -------------------------------------------------------------------
    # 取得系メソッド
    # -------------------------------------------------------------------

    @staticmethod
    def get_by_id(db: Session, user_id: UUID) -> User | None:
        """
        ユーザーIDで1件取得する

        Args:
            db: SQLAlchemy データベースセッション
            user_id: 検索対象のユーザーID（UUID）

        Returns:
            該当するユーザーモデルインスタンス。見つからない場合は None
        """
        # SQLAlchemy 2.x スタイル: select() + scalars().first()
        stmt = select(User).where(User.user_id == user_id)
        return db.execute(stmt).scalars().first()

    @staticmethod
    def get_by_email(db: Session, email: str) -> User | None:
        """
        メールアドレスで1件取得する（ログイン認証時に使用）

        メールアドレスはユニーク制約があるため、最大1件が返されます。

        Args:
            db: SQLAlchemy データベースセッション
            email: 検索対象のメールアドレス

        Returns:
            該当するユーザーモデルインスタンス。見つからない場合は None
        """
        stmt = select(User).where(User.email == email)
        return db.execute(stmt).scalars().first()

    @staticmethod
    def get_all(
        db: Session, skip: int = 0, limit: int = 100
    ) -> list[User]:
        """
        ユーザー一覧を取得する（ページネーション対応）

        Args:
            db: SQLAlchemy データベースセッション
            skip: 先頭からスキップする件数（オフセット）
            limit: 取得する最大件数（デフォルト100件）

        Returns:
            ユーザーモデルインスタンスのリスト
        """
        stmt = select(User).offset(skip).limit(limit)
        return list(db.execute(stmt).scalars().all())

    # -------------------------------------------------------------------
    # 作成メソッド
    # -------------------------------------------------------------------

    @staticmethod
    def create(
        db: Session,
        user_create: UserCreate,
        hashed_password: str,
    ) -> User:
        """
        新規ユーザーをデータベースに登録する

        パスワードは呼び出し元（サービス層）で事前にハッシュ化されたものを
        受け取ります。平文パスワードがリポジトリ層に到達することはありません。

        Args:
            db: SQLAlchemy データベースセッション
            user_create: ユーザー作成スキーマ（username, email, role 等）
            hashed_password: bcrypt 等でハッシュ化済みのパスワード文字列

        Returns:
            作成されたユーザーモデルインスタンス（DB上のIDが採番済み）
        """
        # スキーマの値を使って ORM モデルインスタンスを生成
        db_user = User(
            username=user_create.username,
            email=user_create.email,
            hashed_password=hashed_password,
            role=user_create.role,
            department_id=user_create.department_id,
        )
        # セッションに追加してフラッシュ（IDの採番を確定）
        db.add(db_user)
        db.flush()
        db.commit()
        # 最新の DB 状態をインスタンスに反映
        db.refresh(db_user)
        return db_user

    # -------------------------------------------------------------------
    # 更新メソッド
    # -------------------------------------------------------------------

    @staticmethod
    def update(db: Session, user: User, user_update: UserUpdate) -> User:
        """
        既存ユーザーの情報を部分更新する

        UserUpdate スキーマで None でないフィールドのみを更新対象とします。
        これにより PATCH 的な部分更新が実現されます。

        Args:
            db: SQLAlchemy データベースセッション
            user: 更新対象のユーザーモデルインスタンス（事前に取得済み）
            user_update: 更新内容を含むスキーマ

        Returns:
            更新後のユーザーモデルインスタンス
        """
        # model_dump(exclude_unset=True) で明示的に設定された項目のみ抽出
        update_data = user_update.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            # ORM モデルの属性を動的に更新
            setattr(user, field, value)

        db.flush()
        db.refresh(user)
        return user

    # -------------------------------------------------------------------
    # 削除メソッド
    # -------------------------------------------------------------------

    @staticmethod
    def delete(db: Session, user: User) -> None:
        """
        ユーザーをデータベースから物理削除する

        ※ 論理削除（is_active = False）はサービス層で update メソッドを
          使って実現することも可能です。本メソッドは完全な物理削除を行います。

        Args:
            db: SQLAlchemy データベースセッション
            user: 削除対象のユーザーモデルインスタンス（事前に取得済み）
        """
        db.delete(user)
        db.flush()
