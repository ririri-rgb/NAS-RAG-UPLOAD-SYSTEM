"""
users.py - ユーザー管理APIルーター

ユーザーのCRUD操作を提供するエンドポイント。
- POST /api/users : ユーザー作成（Admin専用）
- GET /api/users/me : 自身の情報取得
- GET /api/users : ユーザー一覧取得（Admin専用）
- PUT /api/users/{user_id} : ユーザー更新（Admin専用）
- DELETE /api/users/{user_id} : ユーザー削除（Admin専用）

設計書 phase1_plan.md に準拠。
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_role
from app.core.security import hash_password
from app.db.session import get_db
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.user import UserCreate, UserResponse, UserUpdate

router = APIRouter(prefix="/api/users", tags=["ユーザー管理"])

# リポジトリインスタンス
user_repo = UserRepository()


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    user_in: UserCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin"))
):
    """
    ユーザー作成API（Admin専用）。

    管理者のみが新規ユーザーを登録できる。
    同一メールアドレスでの重複登録は禁止。

    Args:
        user_in: ユーザー作成リクエスト
        db: データベースセッション
        current_user: 認証済みの管理者ユーザー

    Returns:
        作成されたユーザー情報

    Raises:
        HTTPException(400): メールアドレスが既に登録済みの場合
    """
    # メールアドレスの重複チェック
    existing = user_repo.get_by_email(db=db, email=user_in.email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="このメールアドレスは既に登録されています。"
        )

    # パスワードをハッシュ化してユーザーを作成
    hashed_pw = hash_password(user_in.password)
    user = user_repo.create(db=db, user_create=user_in, hashed_password=hashed_pw)

    return user


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    """
    自身のユーザー情報取得API。

    JWTトークンで認証されたユーザー自身の情報を返す。

    Args:
        current_user: 認証済みユーザー

    Returns:
        ユーザー情報
    """
    return current_user


@router.get("", response_model=list[UserResponse])
def list_users(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin"))
):
    """
    ユーザー一覧取得API（Admin専用）。

    ページネーション対応でユーザー一覧を返す。

    Args:
        skip: スキップ数（オフセット）
        limit: 取得件数の上限
        db: データベースセッション
        current_user: 認証済みの管理者ユーザー

    Returns:
        ユーザー一覧
    """
    return user_repo.get_all(db=db, skip=skip, limit=limit)


@router.put("/{user_id}", response_model=UserResponse)
def update_user(
    user_id: UUID,
    user_update: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin"))
):
    """
    ユーザー情報更新API（Admin専用）。

    指定されたユーザーの情報を更新する。

    Args:
        user_id: 更新対象のユーザーID
        user_update: 更新内容
        db: データベースセッション
        current_user: 認証済みの管理者ユーザー

    Returns:
        更新後のユーザー情報

    Raises:
        HTTPException(404): ユーザーが見つからない場合
    """
    user = user_repo.get_by_id(db=db, user_id=user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ユーザーが見つかりません。"
        )

    updated = user_repo.update(db=db, user=user, user_update=user_update)
    return updated


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin"))
):
    """
    ユーザー削除API（Admin専用）。

    指定されたユーザーをDBから削除する。

    Args:
        user_id: 削除対象のユーザーID
        db: データベースセッション
        current_user: 認証済みの管理者ユーザー

    Raises:
        HTTPException(404): ユーザーが見つからない場合
    """
    user = user_repo.get_by_id(db=db, user_id=user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ユーザーが見つかりません。"
        )

    user_repo.delete(db=db, user=user)
