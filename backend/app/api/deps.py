"""
deps.py - FastAPI 依存性注入 (Dependency Injection)

全APIルーターで共通的に使用するDI関数を定義する。
- データベースセッションの取得
- JWT認証済みユーザーの取得
- ロールベースの認可チェック
"""

from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.user import User
from app.repositories.user_repository import UserRepository

# OAuth2スキーム: /api/auth/login からトークンを取得するフロー
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

# リポジトリのシングルトンインスタンス
user_repo = UserRepository()


def get_current_user(
    db: Session = Depends(get_db),
    token: str = Depends(oauth2_scheme)
) -> User:
    """
    JWTトークンからログイン中のユーザーを取得する。

    認証フロー:
    1. Authorization ヘッダーから Bearer トークンを取得
    2. トークンをデコードして user_id (sub) を取得
    3. DBからユーザーを検索
    4. ユーザーが存在し、アクティブであることを確認

    Args:
        db: データベースセッション（DI）
        token: JWTトークン（DI）

    Returns:
        認証済みのUserオブジェクト

    Raises:
        HTTPException(401): トークンが無効、またはユーザーが見つからない場合
        HTTPException(403): ユーザーが無効化されている場合
    """
    # トークンのデコード（無効な場合はsecurity.py内で401を送出）
    payload = decode_access_token(token)
    user_id_str: str = payload.get("sub")

    if user_id_str is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="トークンのペイロードが不正です。",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id = UUID(user_id_str)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="トークン内のユーザーIDが不正です。",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # DBからユーザーを取得
    user = user_repo.get_by_id(db=db, user_id=user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="ユーザーが見つかりません。",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # アクティブ状態の確認
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="このアカウントは無効化されています。"
        )

    return user


def require_role(required_role: str):
    """
    特定のロールを要求する認可デコレータ（DI関数ファクトリ）。

    使用例:
        @router.post("/users", dependencies=[Depends(require_role("admin"))])
        def create_user(...):
            ...

    Args:
        required_role: 必要なロール名（例: "admin"）

    Returns:
        FastAPI依存関数
    """
    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        """
        ユーザーのロールが要求されたロールと一致するかチェックする。

        Args:
            current_user: 認証済みユーザー

        Returns:
            認証・認可済みのUserオブジェクト

        Raises:
            HTTPException(403): ロールが不足している場合
        """
        if current_user.role != required_role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"この操作には '{required_role}' ロールが必要です。"
            )
        return current_user

    return role_checker
