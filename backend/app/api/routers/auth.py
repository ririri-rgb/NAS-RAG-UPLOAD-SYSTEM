"""
auth.py - 認証APIルーター

JWT認証に関連するエンドポイントを提供する。
- POST /api/auth/login : ログイン（JWTトークン発行）

設計書 phase1_plan.md に準拠。
"""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token, verify_password
from app.db.session import get_db
from app.repositories.user_repository import UserRepository
from app.schemas.auth import LoginRequest, TokenResponse

router = APIRouter(prefix="/api/auth", tags=["認証"])

# リポジトリインスタンス
user_repo = UserRepository()


@router.post("/login", response_model=TokenResponse)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):
    """
    ログインAPI - JWTアクセストークンを発行する。

    OAuth2PasswordRequestForm を使用し、
    username フィールドにメールアドレスを受け取る。
    （OAuth2仕様に準拠したフォーム送信）

    フロー:
    1. メールアドレスでユーザーを検索
    2. パスワードを検証
    3. JWTトークンを生成して返却

    Returns:
        TokenResponse: アクセストークンとトークンタイプ

    Raises:
        HTTPException(401): メールアドレスまたはパスワードが不正な場合
    """
    settings = get_settings()

    # メールアドレスでユーザーを検索（OAuth2フォームではusernameフィールドを使用）
    user = user_repo.get_by_email(db=db, email=form_data.username)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="メールアドレスまたはパスワードが正しくありません。",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # パスワード検証
    if not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="メールアドレスまたはパスワードが正しくありません。",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # アクティブ状態チェック
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="このアカウントは無効化されています。"
        )

    # JWTトークンを生成
    access_token = create_access_token(
        data={"sub": str(user.user_id), "role": user.role},
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )

    return TokenResponse(access_token=access_token)
