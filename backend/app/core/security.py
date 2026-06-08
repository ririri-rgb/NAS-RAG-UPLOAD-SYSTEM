# -*- coding: utf-8 -*-
"""
セキュリティモジュール

パスワードのハッシュ化・検証、およびJWT（JSON Web Token）による
認証トークンの生成・検証機能を提供します。

主な機能:
- hash_password: 平文パスワードをbcryptでハッシュ化
- verify_password: 平文パスワードとハッシュ値の照合
- create_access_token: JWTアクセストークンの生成
- decode_access_token: JWTアクセストークンのデコード・検証

使用ライブラリ:
- bcrypt: パスワードハッシュ化（直接使用、passlib非依存）
- python-jose[cryptography]: JWT操作
"""

from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import HTTPException, status
from jose import JWTError, jwt

from app.core.config import get_settings


# ---------------------------------------------------------------------------
# パスワードハッシュ化
# ---------------------------------------------------------------------------

def hash_password(password: str) -> str:
    """
    平文パスワードをbcryptでハッシュ化する

    bcryptは内部でソルトを自動生成するため、同じパスワードでも
    毎回異なるハッシュ値が生成されます。

    Args:
        password: ハッシュ化する平文パスワード

    Returns:
        str: bcryptでハッシュ化されたパスワード文字列
    """
    password_bytes = password.encode("utf-8")
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password_bytes, salt)
    return hashed.decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """
    平文パスワードとハッシュ化されたパスワードを照合する

    Args:
        plain: 検証する平文パスワード
        hashed: データベースに保存されているハッシュ化パスワード

    Returns:
        bool: パスワードが一致する場合True、それ以外はFalse
    """
    try:
        return bcrypt.checkpw(
            plain.encode("utf-8"),
            hashed.encode("utf-8"),
        )
    except Exception:
        return False


def create_access_token(
    data: dict,
    expires_delta: timedelta | None = None,
) -> str:
    """
    JWTアクセストークンを生成する

    ペイロード（data）に有効期限（exp）を追加してJWTトークンを生成します。
    expires_deltaが指定されない場合は、設定ファイルの
    ACCESS_TOKEN_EXPIRE_MINUTESの値が使用されます。

    Args:
        data: トークンのペイロードに含めるデータ辞書
              （例: {"sub": "user@example.com"}）
        expires_delta: トークンの有効期間（None の場合はデフォルト値を使用）

    Returns:
        str: エンコードされたJWTトークン文字列
    """
    settings = get_settings()

    # ペイロードのコピーを作成（元の辞書を変更しないため）
    to_encode = data.copy()

    # 有効期限の計算
    if expires_delta is not None:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        # デフォルトの有効期限を設定から取得
        expire = datetime.now(timezone.utc) + timedelta(
            minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
        )

    # 有効期限をペイロードに追加
    to_encode.update({"exp": expire})

    # JWTトークンをエンコードして返す
    encoded_jwt: str = jwt.encode(
        to_encode,
        settings.JWT_SECRET,
        algorithm=settings.JWT_ALGORITHM,
    )
    return encoded_jwt


def decode_access_token(token: str) -> dict:
    """
    JWTアクセストークンをデコード・検証する

    トークンの署名と有効期限を検証し、ペイロードを返します。
    無効なトークンや期限切れのトークンの場合はHTTPExceptionを発生させます。

    Args:
        token: デコードするJWTトークン文字列

    Returns:
        dict: デコードされたトークンのペイロード辞書

    Raises:
        HTTPException: トークンが無効または期限切れの場合（401 Unauthorized）
    """
    settings = get_settings()

    try:
        # トークンをデコード（署名と有効期限を自動検証）
        payload: dict = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
        )
        return payload

    except JWTError:
        # JWTの署名不正・有効期限切れ・フォーマット不正などの場合
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="トークンの検証に失敗しました。無効または期限切れのトークンです。",
            headers={"WWW-Authenticate": "Bearer"},
        )
