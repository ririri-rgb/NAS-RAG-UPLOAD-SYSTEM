# -*- coding: utf-8 -*-
"""
データベースセッション管理モジュール

SQLAlchemyのエンジンとセッションファクトリを構成し、
FastAPIのDependency Injectionで使用するセッションジェネレータを提供します。

このモジュールでは同期的なSQLAlchemyセッションを使用しています。
get_db() はFastAPIの Depends() で使用するジェネレータ関数で、
リクエストごとにセッションを生成し、リクエスト終了時に自動的にクローズします。

使用方法:
    from fastapi import Depends
    from sqlalchemy.orm import Session
    from app.db.session import get_db

    @router.get("/items")
    def get_items(db: Session = Depends(get_db)):
        return db.query(Item).all()
"""

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

# ---------------------------------------------------------------------------
# アプリケーション設定の取得
# ---------------------------------------------------------------------------
settings = get_settings()

# ---------------------------------------------------------------------------
# SQLAlchemy エンジンの作成
# ---------------------------------------------------------------------------
# pool_pre_ping=True: コネクションプールから取得する際に接続確認を行い、
#   切断されたコネクションを自動的に再接続します。
#   長時間アイドル状態のコネクションがタイムアウトしている場合に有効です。
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
)

# ---------------------------------------------------------------------------
# セッションファクトリの作成
# ---------------------------------------------------------------------------
# autocommit=False: 明示的にcommit()を呼ぶまでトランザクションをコミットしない
# autoflush=False: 明示的にflush()を呼ぶまでSQLを発行しない
#   （クエリ実行前の意図しないフラッシュを防止）
# bind=engine: このセッションファクトリで生成されるセッションが使用するエンジン
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


def get_db() -> Generator[Session, None, None]:
    """
    データベースセッションを提供するジェネレータ関数

    FastAPIのDependency Injection（Depends）で使用します。
    yieldでセッションを返し、リクエスト処理完了後（正常・異常問わず）に
    finallyブロックでセッションをクローズします。

    Yields:
        Session: SQLAlchemyデータベースセッション

    使用例:
        @router.get("/users")
        def list_users(db: Session = Depends(get_db)):
            return db.query(User).all()
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        # リクエスト処理完了後、必ずセッションをクローズ
        # コネクションをプールに返却します
        db.close()
