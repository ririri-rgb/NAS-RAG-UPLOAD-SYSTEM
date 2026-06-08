# -*- coding: utf-8 -*-
"""
文書関連スキーマ (Document Schemas)

文書のアップロード・保存・ステータス取得 API で使用する
リクエスト・レスポンスのデータ構造を定義します。
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class DocumentEntityResponse(BaseModel):
    """文書メタデータ内の型付きエンティティ"""

    name: str
    entity_type: str


class DocumentMetadataResponse(BaseModel):
    """フロントエンド表示用の文書メタデータ"""

    keywords: list[str] = Field(default_factory=list)
    entities: list[DocumentEntityResponse] = Field(default_factory=list)
    project_names: list[str] = Field(default_factory=list)
    customer_names: list[str] = Field(default_factory=list)
    products_or_equipments: list[str] = Field(default_factory=list)
    business_category: str | None = None
    confidentiality: str | None = None


# ---------------------------------------------------------------------------
# アップロードレスポンス
# ---------------------------------------------------------------------------
class UploadResponse(BaseModel):
    """
    ファイルアップロード完了時のレスポンス (API-01)

    アップロード直後にクライアントへ返すデータです。
    - upload_id: アップロードされた文書の一意識別子（UUID）
      ※ 以降のAPI呼び出し（解析・保存・ステータス確認等）で使用
    - file_name: アップロードされたオリジナルファイル名
    """

    upload_id: UUID  # document_id と同義。後続 API の識別キー
    file_name: str  # クライアントが送信した元のファイル名


# ---------------------------------------------------------------------------
# 文書情報レスポンス
# ---------------------------------------------------------------------------
class DocumentResponse(BaseModel):
    """
    文書のメタデータを返すレスポンスモデル (API-07 等)

    文書一覧取得や詳細取得で使用します。
    SQLAlchemy の ORM モデルから直接変換可能です。
    - document_id: 文書の一意識別子（UUID）
    - file_name: ファイル名（NAS保存後は保存時の名前に更新される場合あり）
    - file_path: 実体ファイルのフルパス（temp or NAS）
    - folder_path: 論理的な保存フォルダパス（例: "A社/設計"）
    - file_size: ファイルサイズ（バイト）
    - file_type: MIME タイプ or 拡張子（例: "application/pdf"）
    - status: 処理ステータス（uploading / analyzing / completed / error）
    - error_message: エラー発生時の詳細メッセージ
    - created_at: レコード作成日時
    - updated_at: レコード最終更新日時
    """

    document_id: UUID
    file_name: str
    file_path: str
    folder_path: str | None  # NAS 保存前は None
    file_size: int | None  # ファイルサイズ（バイト単位）
    file_type: str | None  # MIME タイプまたは拡張子
    status: str  # 処理ステータス
    error_message: str | None  # エラー時のみ値が入る
    created_at: datetime | None
    updated_at: datetime | None

    # SQLAlchemy ORM モデルからの自動変換を有効化
    model_config = {"from_attributes": True}


class DocumentListItemResponse(BaseModel):
    """文書一覧画面向けレスポンス"""

    document_id: UUID
    file_name: str
    status: str
    title: str | None = None
    summary: str | None = None
    department: str | None = None
    document_type: str | None = None
    suggested_filename: str | None = None
    keywords: list[str] = Field(default_factory=list)
    customer_names: list[str] = Field(default_factory=list)
    project_names: list[str] = Field(default_factory=list)
    created_at: datetime | None = None
    updated_at: datetime | None = None


class DeletedDocumentListItemResponse(DocumentListItemResponse):
    """管理者向け削除済み文書一覧レスポンス"""

    deleted_at: datetime
    deleted_by: UUID | None = None


class RestoreDocumentResponse(BaseModel):
    """削除済み文書の復元レスポンス"""

    document_id: UUID
    status: str


class DocumentDetailResponse(BaseModel):
    """文書詳細画面向けレスポンス"""

    id: UUID
    filename: str
    original_filename: str
    file_size: int
    mime_type: str | None
    status: str
    progress: int
    title: str | None
    summary: str | None
    department: str | None
    document_type: str | None
    suggested_filename: str | None
    metadata_json: DocumentMetadataResponse
    uploaded_by: str
    created_at: datetime | None
    updated_at: datetime | None


class MetadataCommitPayload(BaseModel):
    """ユーザーが確定した文書メタデータ"""

    title: str | None = None
    selected_title: str | None = None
    summary: str = Field(min_length=1)
    department: str | None = None
    document_type: str | None = None
    keywords: list[str] = Field(default_factory=list)
    entities: list[DocumentEntityResponse] = Field(default_factory=list)
    project_names: list[str] = Field(default_factory=list)
    customer_names: list[str] = Field(default_factory=list)
    products_or_equipments: list[str] = Field(default_factory=list)
    suggested_filename: str | None = None

    @model_validator(mode="after")
    def validate_title(self) -> "MetadataCommitPayload":
        title = self.selected_title or self.title
        if not title or not title.strip():
            raise ValueError("title または selected_title は必須です。")
        return self


class MetadataCommitRequest(BaseModel):
    """メタデータ確定リクエスト"""

    metadata: MetadataCommitPayload


class MetadataCommitResponse(BaseModel):
    """メタデータ確定レスポンス"""

    document_id: UUID
    status: str


class DocumentTextPreviewResponse(BaseModel):
    """抽出テキストプレビューレスポンス"""

    document_id: UUID
    text: str


class OllamaTestResponse(BaseModel):
    """Ollama疎通テストレスポンス"""

    status: str
    response: str


# ---------------------------------------------------------------------------
# 保存リクエスト
# ---------------------------------------------------------------------------
class SaveRequest(BaseModel):
    """
    文書を NAS（指定フォルダ）へ本保存するリクエスト (API-04)

    クライアントが保存先フォルダとファイル名を指定して送信します。
    - upload_id: 対象文書の UUID（アップロード時に取得した値）
    - folder: 保存先フォルダの論理パス（例: "A社/設計"）
      ※ パストラバーサル対策のバリデーションが適用されます
    - filename: 保存時のファイル名（リネーム可能）
    """

    upload_id: UUID  # アップロード時に返却された document_id
    folder: str  # 保存先の論理フォルダパス
    filename: str  # 保存時のファイル名


# ---------------------------------------------------------------------------
# ステータスレスポンス
# ---------------------------------------------------------------------------
class StatusResponse(BaseModel):
    """
    処理ステータス取得レスポンス (API-06)

    バックグラウンド処理（解析・OCR等）の進捗状況を返します。
    - status: 現在の処理ステータス
      （"uploading" / "analyzing" / "completed" / "error"）
    - progress: 進捗率（0〜100 の整数）
    - error_message: エラー発生時の詳細メッセージ（正常時は None）
    """

    status: str  # 処理ステータス文字列
    progress: int  # 進捗率 (0-100)
    error_message: str | None = None  # エラー時のメッセージ
