"""
アプリケーション設定モジュール（セーフティ修正版）

このファイルは公開用ブランチ向けに、デフォルトで機密値を持たないように変更されています。
環境変数は実行環境で必ず設定してください。
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    アプリケーション設定クラス
    環境変数または.envファイルから設定値を読み込みます。
    各フィールドは対応する環境変数名（大文字）から自動的にマッピングされます。
    """

    # =========================================================================
    # PostgreSQL データベース接続設定
    # =========================================================================
    POSTGRES_USER: str = "postgres"
    """PostgreSQLのユーザー名"""

    POSTGRES_PASSWORD: str = ""
    """PostgreSQLのパスワード（本番では必ず環境変数で設定すること）"""

    POSTGRES_DB: str = "upload_system_db"
    """PostgreSQLのデータベース名"""

    POSTGRES_HOST: str = "localhost"
    """PostgreSQLのホスト名またはIPアドレス"""

    POSTGRES_PORT: int = 5432
    """PostgreSQLのポート番号"""

    # =========================================================================
    # JWT認証トークン設定
    # =========================================================================
    JWT_SECRET: str = ""
    """JWTトークンの署名に使用するシークレットキー（必須）"""

    JWT_ALGORITHM: str = "HS256"
    """JWTトークンの署名アルゴリズム（デフォルト: HS256）"""

    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    """アクセストークンの有効期限（分単位、デフォルト: 60分）"""

    # =========================================================================
    # 初期スーパーユーザー設定
    # =========================================================================
    FIRST_SUPERUSER_EMAIL: str = "admin@example.com"
    """初回起動時に自動作成されるスーパーユーザーのメールアドレス"""

    FIRST_SUPERUSER_PASSWORD: str = ""
    """初回スーパーユーザーのパスワード（本番では必ず環境変数で設定すること）"""

    # =========================================================================
    # ファイルストレージ設定
    # =========================================================================
    UPLOAD_DIR: str = ""
    """アップロードされたファイルの保存先ディレクトリ（未設定時は backend/uploads）"""

    TEMP_DIR: str = ""
    """一時ファイルの保存先ディレクトリ（未設定時は backend/temp）"""

    NAS_ROOT_PATH: str = ""
    """NAS（ネットワークアタッチドストレージ）のルートパス（未設定時は backend/nas_storage）"""

    MAX_UPLOAD_SIZE_MB: int = 50
    """アップロード可能なファイルの最大サイズ（MB単位、デフォルト: 50MB）"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    @property
    def database_url(self) -> str:
        return (
            f"postgresql://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )


@lru_cache()
def get_settings() -> Settings:
    """
    アプリケーション設定のシングルトンインスタンスを取得する
    起動時に必要なシークレットが設定されているかチェックします。
    """
    settings = Settings()

    # 必須チェック
    missing = []
    if not settings.POSTGRES_PASSWORD:
        missing.append('POSTGRES_PASSWORD')
    if not settings.JWT_SECRET:
        missing.append('JWT_SECRET')
    if not settings.FIRST_SUPERUSER_PASSWORD:
        # 初期管理者は開発時のみ自動作成する想定。
        # 本番では管理者を別途作成する運用を推奨します。
        missing.append('FIRST_SUPERUSER_PASSWORD')

    if missing:
        raise RuntimeError(
            f"Missing required environment variables: {', '.join(missing)}. "
            "Set them in your environment or .env file before starting the application."
        )

    return settings
