"""
main.py - FastAPI アプリケーションエントリポイント

AI文書登録支援システムのバックエンドサーバー。

Phase1 で実装するAPI:
- 認証 (Login, JWT)
- ユーザー管理 (CRUD)
- 文書管理 (Upload, Analyze, Save, Status, List, Download)

起動コマンド:
    uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SessionLocal, engine
from app.db.base import Base  # noqa: F401 - Alembicおよびテーブル自動検出に必要
from app.api.routers import auth, users, documents, rag
from app.repositories.user_repository import UserRepository

# ログ設定
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    アプリケーションのライフサイクル管理。

    起動時:
    - 初期管理者ユーザーの作成（存在しない場合）

    終了時:
    - リソースのクリーンアップ
    """
    settings = get_settings()
    logger.info("アプリケーション起動中...")

    # 初期管理者ユーザーの作成
    # .env の FIRST_SUPERUSER_EMAIL / FIRST_SUPERUSER_PASSWORD を使用
    try:
        with SessionLocal() as db:
            user_repo = UserRepository()
            admin = user_repo.get_by_email(db=db, email=settings.FIRST_SUPERUSER_EMAIL)
            if admin is None:
                from app.schemas.user import UserCreate
                admin_create = UserCreate(
                    username="admin",
                    email=settings.FIRST_SUPERUSER_EMAIL,
                    password=settings.FIRST_SUPERUSER_PASSWORD,
                    role="admin"
                )
                hashed_pw = hash_password(settings.FIRST_SUPERUSER_PASSWORD)
                user_repo.create(db=db, user_create=admin_create, hashed_password=hashed_pw)
                logger.info(f"初期管理者ユーザーを作成しました: {settings.FIRST_SUPERUSER_EMAIL}")
            else:
                logger.info("初期管理者ユーザーは既に存在します。")
    except Exception as e:
        logger.warning(f"初期管理者ユーザー作成時にエラーが発生しました: {e}")

    yield  # アプリケーション実行中

    logger.info("アプリケーション終了...")


# FastAPIアプリケーションの作成
app = FastAPI(
    title="AI文書登録支援システム API",
    description="社内文書の登録・管理・検索を支援するAIシステムのバックエンドAPI",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS設定（フロントエンドからのアクセスを許可）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 本番環境ではフロントエンドのドメインに制限すること
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ルーターの登録
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(documents.router)
app.include_router(rag.router)


@app.get("/health", tags=["ヘルスチェック"])
def health_check():
    """
    ヘルスチェックエンドポイント。

    サーバーが正常に稼働していることを確認するための簡易エンドポイント。
    Docker Compose の healthcheck や疎通確認スクリプトで使用。

    Returns:
        {"status": "ok"}
    """
    return {"status": "ok"}
