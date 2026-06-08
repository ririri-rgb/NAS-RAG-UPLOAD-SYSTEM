"""
env.py - Alembic マイグレーション環境設定

Alembic がマイグレーションスクリプトを実行する際の設定を行う。
- アプリケーションの Settings からDB接続URLを取得
- SQLAlchemy Base のメタデータを参照してオートジェネレートを有効化
"""

import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

# backendディレクトリをPythonパスに追加
# Alembic実行時に app.* モジュールをインポート可能にする
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.db.base import Base  # 全モデルのメタデータを含む

# Alembic Config オブジェクト
config = context.config

# ログ設定
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# メタデータターゲット: Alembic のオートジェネレートで使用
target_metadata = Base.metadata

# 環境変数からDB接続URLを設定
settings = get_settings()
config.set_main_option("sqlalchemy.url", settings.database_url)


def run_migrations_offline() -> None:
    """
    オフラインモードでマイグレーションを実行する。

    DBに接続せずSQLスクリプトのみを生成する場合に使用。
    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """
    オンラインモードでマイグレーションを実行する。

    実際のDB接続を使用してマイグレーションを適用する。
    """
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
