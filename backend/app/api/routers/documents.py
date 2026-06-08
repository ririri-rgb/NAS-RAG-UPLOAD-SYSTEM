"""
documents.py - 文書管理APIルーター

文書のアップロード・解析・保存・取得に関するエンドポイントを提供する。

Phase1 で実装するAPI:
- POST /api/upload       : API-01 ファイルアップロード
- POST /api/analyze/{id} : API-02 文書解析開始（モックジョブ登録）
- POST /api/save         : API-04 保存実行
- GET  /api/status/{id}  : API-06 処理ステータス取得
- GET  /api/documents    : API-07 文書一覧取得
- GET  /api/documents/{id}/download : API-08 文書ダウンロード

Phase2 以降で実装するAPI（本ファイルには含めない）:
- GET  /api/recommend/{id} : API-03 推薦取得
- POST /api/chat           : API-05 RAGチャット検索
"""

import json
import logging
import shutil
from pathlib import Path
from uuid import UUID

import httpx
import magic
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_role
from app.core.config import get_settings
from app.db.session import SessionLocal, get_db
from app.models.chunk import DocumentChunk
from app.models.document import Document
from app.models.document_embedding import DocumentEmbedding
from app.models.similarity_history import SimilarityHistory
from app.models.tag import DynamicTag, StaticTag
from app.models.task import Task
from app.models.user import User
from app.repositories.document_repository import DocumentRepository
from app.services.file_storage import FileStorageService
from app.services.job_manager import JobManager
from app.schemas.document import (
    DocumentDetailResponse,
    DeletedDocumentListItemResponse,
    DocumentListItemResponse,
    DocumentMetadataResponse,
    DocumentResponse,
    DocumentTextPreviewResponse,
    MetadataCommitRequest,
    MetadataCommitResponse,
    OllamaTestResponse,
    RestoreDocumentResponse,
    SaveRequest,
    StatusResponse,
    UploadResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["文書管理"])

ALLOWED_EXTENSIONS_TO_MIME = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".txt": "text/plain",
    ".csv": "text/csv",
}

OFFICE_EXTENSIONS = {".docx", ".pptx", ".xlsx"}
OFFICE_CONTAINER_MIMES = {"application/zip", "application/octet-stream"}

# サービス・リポジトリのインスタンス
doc_repo = DocumentRepository()
file_storage = FileStorageService()
job_manager = JobManager()


def _ensure_document_access(document, current_user: User) -> None:
    """一般ユーザーが他ユーザーの文書にアクセスできないようにする。"""
    if current_user.role != "admin" and document.user_id != current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この文書へのアクセス権がありません。"
        )


def _get_latest_static_tag(db: Session, document_id: UUID) -> StaticTag | None:
    """文書に紐づく最新の static_tags レコードを取得する。"""
    stmt = (
        select(StaticTag)
        .where(StaticTag.document_id == document_id)
        .order_by(StaticTag.created_at.desc())
        .limit(1)
    )
    return db.execute(stmt).scalars().first()


def _get_latest_metadata(db: Session, document_id: UUID) -> dict:
    """static_tags.tag_data から最新の文書メタデータを取得する。"""
    static_tag = _get_latest_static_tag(db=db, document_id=document_id)
    if static_tag is None or not static_tag.tag_data:
        logger.warning(f"文書メタデータが未生成です: document_id={document_id}")
        return {}

    try:
        parsed = json.loads(static_tag.tag_data)
        if isinstance(parsed, dict):
            return parsed
        logger.warning(f"文書メタデータJSONがobjectではありません: document_id={document_id}")
        return {}
    except json.JSONDecodeError as e:
        logger.warning(f"文書メタデータJSONの解析に失敗: document_id={document_id}, error={e}")
        return {}


def _parse_metadata_json(tag_data: str | None, document_id: UUID) -> dict:
    if not tag_data:
        return {}

    try:
        parsed = json.loads(tag_data)
        if isinstance(parsed, dict):
            return parsed
        logger.warning(f"文書メタデータJSONがobjectではありません: document_id={document_id}")
        return {}
    except json.JSONDecodeError as e:
        logger.warning(f"文書メタデータJSONの解析に失敗: document_id={document_id}, error={e}")
        return {}


def _get_latest_metadata_map(db: Session, document_ids: list[UUID]) -> dict[UUID, dict]:
    """複数文書の最新 static_tags.tag_data をまとめて取得する。"""
    if not document_ids:
        return {}

    stmt = (
        select(StaticTag)
        .where(StaticTag.document_id.in_(document_ids))
        .order_by(StaticTag.document_id, StaticTag.created_at.desc())
    )
    metadata_by_doc: dict[UUID, dict] = {}
    for static_tag in db.execute(stmt).scalars().all():
        if static_tag.document_id in metadata_by_doc:
            continue
        metadata_by_doc[static_tag.document_id] = _parse_metadata_json(
            static_tag.tag_data,
            static_tag.document_id,
        )

    return metadata_by_doc


def _as_list(value) -> list:
    if isinstance(value, list):
        return value
    return []


def _as_optional_str(value) -> str | None:
    if isinstance(value, str):
        return value
    return None


def _as_entities(value) -> list[dict]:
    entities = []
    for item in _as_list(value):
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        entity_type = item.get("entity_type")
        if isinstance(name, str) and isinstance(entity_type, str):
            entities.append({"name": name, "entity_type": entity_type})
    return entities


def _build_detail_response(document, metadata: dict, progress: int = 100) -> DocumentDetailResponse:
    """Document ORM と metadata dict からフロント向け詳細レスポンスを組み立てる。"""
    metadata_json = DocumentMetadataResponse(
        keywords=_as_list(metadata.get("keywords")),
        entities=_as_entities(metadata.get("entities")),
        project_names=_as_list(metadata.get("project_names")),
        customer_names=_as_list(metadata.get("customer_names")),
        products_or_equipments=_as_list(metadata.get("products_or_equipments")),
        business_category=_as_optional_str(metadata.get("business_category")),
        confidentiality=_as_optional_str(metadata.get("confidentiality")),
    )

    return DocumentDetailResponse(
        id=document.document_id,
        filename=document.file_name,
        original_filename=document.file_name,
        file_size=document.file_size or 0,
        mime_type=document.file_type,
        status=document.status,
        progress=progress,
        title=_as_optional_str(metadata.get("title")),
        summary=_as_optional_str(metadata.get("summary")),
        department=_as_optional_str(metadata.get("department")),
        document_type=_as_optional_str(metadata.get("document_type")),
        suggested_filename=document.suggested_filename,
        metadata_json=metadata_json,
        uploaded_by=str(document.user_id) if document.user_id else "system",
        created_at=document.created_at,
        updated_at=document.updated_at,
    )


def _build_list_item_response(document, metadata: dict) -> DocumentListItemResponse:
    """Document ORM と metadata dict から一覧レスポンスを組み立てる。"""
    return DocumentListItemResponse(
        document_id=document.document_id,
        file_name=document.file_name,
        status=document.status,
        title=_as_optional_str(metadata.get("title")),
        summary=_as_optional_str(metadata.get("summary")),
        department=_as_optional_str(metadata.get("department")),
        document_type=_as_optional_str(metadata.get("document_type")),
        suggested_filename=document.suggested_filename,
        keywords=_as_list(metadata.get("keywords")),
        customer_names=_as_list(metadata.get("customer_names")),
        project_names=_as_list(metadata.get("project_names")),
        created_at=document.created_at,
        updated_at=document.updated_at,
    )


def _build_deleted_list_item_response(document, metadata: dict) -> DeletedDocumentListItemResponse:
    """削除済み文書の管理者向け一覧レスポンスを組み立てる。"""
    if document.deleted_at is None:
        raise ValueError("deleted_at がない文書は削除済み一覧へ返せません。")

    return DeletedDocumentListItemResponse(
        document_id=document.document_id,
        file_name=document.file_name,
        status=document.status,
        title=_as_optional_str(metadata.get("title")),
        summary=_as_optional_str(metadata.get("summary")),
        department=_as_optional_str(metadata.get("department")),
        document_type=_as_optional_str(metadata.get("document_type")),
        suggested_filename=document.suggested_filename,
        keywords=_as_list(metadata.get("keywords")),
        customer_names=_as_list(metadata.get("customer_names")),
        project_names=_as_list(metadata.get("project_names")),
        created_at=document.created_at,
        updated_at=document.updated_at,
        deleted_at=document.deleted_at,
        deleted_by=document.deleted_by,
    )


def _metadata_payload_to_dict(commit_req: MetadataCommitRequest) -> dict:
    """commit request を static_tags.tag_data のJSON形に正規化する。"""
    payload = commit_req.metadata
    title = payload.selected_title or payload.title or ""
    return {
        "title": title.strip(),
        "summary": payload.summary,
        "department": payload.department,
        "document_type": payload.document_type,
        "keywords": payload.keywords,
        "entities": [entity.model_dump() for entity in payload.entities],
        "project_names": payload.project_names,
        "customer_names": payload.customer_names,
        "products_or_equipments": payload.products_or_equipments,
    }


def _delete_uploaded_file_for_purge(document: Document) -> dict[str, bool | str]:
    """完全削除対象文書の実ファイルと空の文書ディレクトリを削除する。"""
    file_path = Path(document.file_path)
    result: dict[str, bool | str] = {
        "file_path": str(file_path),
        "file_deleted": False,
        "directory_deleted": False,
    }

    if not file_path.exists():
        logger.warning(
            "purge file missing: doc_id=%s path=%s",
            document.document_id,
            file_path,
        )
        return result

    if file_path.is_dir():
        shutil.rmtree(file_path)
        result["file_deleted"] = True
        result["directory_deleted"] = True
        return result

    file_path.unlink()
    result["file_deleted"] = True

    parent = file_path.parent
    if parent.name == str(document.document_id) and parent.exists():
        try:
            parent.rmdir()
            result["directory_deleted"] = True
        except OSError:
            logger.info(
                "purge document directory kept because it is not empty: doc_id=%s dir=%s",
                document.document_id,
                parent,
            )

    return result


def _detect_upload_mime(file_name: str, file_content: bytes) -> str:
    """拡張子とMagic Bytesから保存用MIMEタイプを決定する。"""
    suffix = Path(file_name).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS_TO_MIME:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"サポートされていないファイル拡張子です: {suffix or '(なし)'}",
        )

    detected_mime = magic.from_buffer(file_content, mime=True)
    expected_mime = ALLOWED_EXTENSIONS_TO_MIME[suffix]

    if detected_mime == expected_mime:
        return expected_mime

    if suffix in OFFICE_EXTENSIONS and detected_mime in OFFICE_CONTAINER_MIMES:
        return expected_mime

    # CSV/TXTは環境によりtext/plainやtext/csvとして検出が揺れるため許可する。
    if suffix in {".txt", ".csv"} and detected_mime.startswith("text/"):
        return expected_mime

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"サポートされていないファイル形式です: {detected_mime}",
    )


@router.post("/api/upload", response_model=UploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_file(
    file: UploadFile,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    API-01: ファイルアップロード

    設計書要件:
    - 1リクエストあたり最大50MBのサイズ制限
    - ファイルヘッダ（Magic Bytes）によるMIMEタイプの厳格な検証
    - アップロード成功時に upload_id と file_name を返却

    処理フロー:
    1. ファイルサイズのバリデーション
    2. MIMEタイプの検証（Magic Bytes）
    3. ファイルを一時ディレクトリに保存
    4. SHA256ハッシュ値の計算（重複検出用）
    5. DBにドキュメントレコードを作成（status: uploading）

    Returns:
        UploadResponse: upload_id と file_name
    """
    settings = get_settings()

    # ファイルの内容を読み込む
    file_content = await file.read()

    # ファイルサイズのバリデーション（50MB制限）
    max_size = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(file_content) > max_size:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"ファイルサイズが上限（{settings.MAX_UPLOAD_SIZE_MB}MB）を超えています。"
        )

    # 拡張子とMagic Bytes によるMIMEタイプの検証
    detected_mime = _detect_upload_mime(file.filename or "unknown", file_content)

    # DBにドキュメントレコードを仮作成（ファイルパスは後で更新）
    document = doc_repo.create(
        db=db,
        file_name=file.filename or "unknown",
        file_path="",  # 一時保存後に更新
        file_size=len(file_content),
        file_type=detected_mime,
        hash_value="",  # ハッシュ計算後に更新
        user_id=current_user.user_id,
    )
    logger.info("document created")

    # 一時ディレクトリにファイルを保存
    temp_path = file_storage.save_temp_file(
        file_content=file_content,
        document_id=document.document_id,
        original_filename=file.filename or "unknown"
    )

    # SHA256ハッシュ値を計算
    hash_value = file_storage.calculate_hash(temp_path)

    # 重複チェック: 同一ハッシュのファイルが既に存在するか確認
    existing_doc = doc_repo.get_by_hash(db=db, hash_value=hash_value)
    if existing_doc and existing_doc.document_id != document.document_id:
        logger.warning(f"重複ファイル検出: hash={hash_value}, existing_id={existing_doc.document_id}")
        _ensure_document_access(existing_doc, current_user)
        db.delete(document)
        db.commit()
        try:
            temp_file = Path(temp_path)
            temp_file.unlink(missing_ok=True)
            temp_file.parent.rmdir()
        except OSError as cleanup_error:
            logger.warning(f"重複ファイルの一時ファイル削除に失敗: {cleanup_error}")
        return UploadResponse(
            upload_id=existing_doc.document_id,
            file_name=existing_doc.file_name,
        )

    # ファイルパスとハッシュ値をDBに反映
    document.file_path = temp_path
    document.hash_value = hash_value
    db.commit()
    db.refresh(document)

    logger.info(f"ファイルアップロード完了: doc_id={document.document_id}, file={file.filename}")

    return UploadResponse(
        upload_id=document.document_id,
        file_name=document.file_name
    )


@router.post("/api/analyze/{doc_id}", status_code=status.HTTP_202_ACCEPTED)
async def analyze_document(
    doc_id: UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    API-02: 文書解析開始（Phase1: ジョブ登録 + モック実行）

    設計書要件:
    - ジョブキューへのタスク送信（非同期処理開始）
    - レスポンスとして {\"status\": \"processing\"} を返却

    Phase1 では:
    - JobManagerにモックジョブを登録
    - BackgroundTasksでモック解析処理を非同期実行
    - 実際のAI処理（Docling, EasyOCR, Embedding, LLM）は実装しない

    Returns:
        処理開始のステータス
    """
    # ドキュメントの存在確認
    document = doc_repo.get_by_id(db=db, document_id=doc_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定された文書が見つかりません。"
        )

    # ドキュメントのステータスを 'analyzing' に更新
    doc_repo.update_status(db=db, document=document, status="analyzing")

    # ジョブをDBに登録
    task = job_manager.register_job(db=db, document_id=doc_id, task_type="document_analysis")

    # flush済みのトランザクションをコミット
    db.commit()

    # BackgroundTasks で文書解析パイプラインを非同期実行
    # Phase2-1: Docling/EasyOCR → 正規化 → チャンク分割 → DB保存
    # 注意: BackgroundTask内では新しいDBセッションを使用する必要がある
    background_tasks.add_task(
        job_manager.execute_document_analysis,
        db_session_factory=SessionLocal,
        task_id=task.id,
        document_id=doc_id,
    )

    logger.info(f"解析ジョブ登録完了: doc_id={doc_id}, task_id={task.id}")

    return {"status": "processing"}


@router.post("/api/save", response_model=DocumentResponse)
def save_document(
    save_req: SaveRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    API-04: 保存実行

    設計書要件:
    - Directory Traversal対策: folderパラメータに対する厳密なバリデーション
    - ../等を禁止し、許可されたルートディレクトリ内か絶対パス検証を実施

    処理フロー:
    1. ドキュメントの存在確認
    2. パストラバーサル検証（folder, filename の両方）
    3. 一時ファイルをNASにコピー
    4. DBのファイルパス・フォルダ情報を更新
    5. ステータスを 'completed' に更新

    Returns:
        DocumentResponse: 更新後のドキュメント情報
    """
    # ドキュメントの存在確認
    document = doc_repo.get_by_id(db=db, document_id=save_req.upload_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定された文書が見つかりません。"
        )

    # NASへの本保存（パストラバーサル検証含む）
    nas_path = file_storage.save_to_nas(
        temp_file_path=document.file_path,
        folder=save_req.folder,
        filename=save_req.filename
    )

    # DB更新: NAS保存先情報を記録
    doc_repo.update_save_info(
        db=db,
        document=document,
        folder_path=save_req.folder,
        file_name=save_req.filename,
        file_path=nas_path
    )

    # ステータスを 'completed' に更新
    doc_repo.update_status(db=db, document=document, status="completed")

    # トランザクションをコミット
    db.commit()
    db.refresh(document)

    logger.info(f"文書保存完了: doc_id={save_req.upload_id}, nas_path={nas_path}")

    return document


@router.get("/api/status/{doc_id}", response_model=StatusResponse)
def get_status(
    doc_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    API-06: 処理ステータス取得

    設計書レスポンス仕様:
    {
        \"status\": \"analyzing\",
        \"progress\": 50,
        \"error_message\": null
    }

    ドキュメントに紐づく最新のタスクからステータスを取得する。
    タスクが存在しない場合は、ドキュメント自体のステータスを返す。

    Returns:
        StatusResponse: ステータス、進捗率、エラーメッセージ
    """
    # ドキュメントの存在確認
    document = doc_repo.get_by_id(db=db, document_id=doc_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定された文書が見つかりません。"
        )

    # 最新のタスクステータスを取得
    task = job_manager.get_task_status(db=db, document_id=doc_id)

    if task:
        return StatusResponse(
            status=task.status,
            progress=task.progress,
            error_message=task.error_message
        )
    else:
        # タスクが未登録の場合はドキュメントのステータスを返す
        return StatusResponse(
            status=document.status or "uploading",
            progress=0 if document.status != "completed" else 100,
            error_message=document.error_message
        )


@router.get("/api/documents", response_model=list[DocumentListItemResponse])
def list_documents(
    skip: int = Query(0, ge=0),
    page: int | None = Query(None, ge=1),
    limit: int = Query(100, ge=1, le=100),
    status_filter: str | None = Query(None, alias="status"),
    department: str | None = None,
    document_type: str | None = None,
    customer: str | None = None,
    keyword: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    API-07: 文書一覧取得

    設計書要件:
    - 認可に基づくフィルタリング
    - Admin は全文書を取得可能
    - 一般ユーザーは自身がアップロードした文書のみ

    Returns:
        文書一覧
    """
    stmt = select(Document).where(Document.deleted_at.is_(None))
    if current_user.role != "admin":
        stmt = stmt.where(Document.user_id == current_user.user_id)
    if status_filter:
        stmt = stmt.where(Document.status == status_filter)
    stmt = stmt.order_by(Document.created_at.desc())

    documents = list(db.execute(stmt).scalars().all())
    metadata_by_doc = _get_latest_metadata_map(
        db=db,
        document_ids=[document.document_id for document in documents],
    )

    items = [
        _build_list_item_response(
            document=document,
            metadata=metadata_by_doc.get(document.document_id, {}),
        )
        for document in documents
    ]

    if department:
        items = [item for item in items if item.department == department]
    if document_type:
        items = [item for item in items if item.document_type == document_type]
    if customer:
        items = [
            item
            for item in items
            if any(customer in customer_name for customer_name in item.customer_names)
        ]
    if keyword:
        items = [
            item
            for item in items
            if any(keyword in item_keyword for item_keyword in item.keywords)
        ]

    offset = (page - 1) * limit if page is not None else skip
    return items[offset:offset + limit]


@router.get("/api/admin/documents/deleted", response_model=list[DeletedDocumentListItemResponse])
def list_deleted_documents(
    skip: int = Query(0, ge=0),
    page: int | None = Query(None, ge=1),
    limit: int = Query(100, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    """管理者向けに論理削除済み文書一覧を返す。"""
    stmt = (
        select(Document)
        .where(Document.deleted_at.is_not(None))
        .order_by(Document.deleted_at.desc(), Document.created_at.desc())
    )
    offset = (page - 1) * limit if page is not None else skip
    documents = list(db.execute(stmt.offset(offset).limit(limit)).scalars().all())
    metadata_by_doc = _get_latest_metadata_map(
        db=db,
        document_ids=[document.document_id for document in documents],
    )

    return [
        _build_deleted_list_item_response(
            document=document,
            metadata=metadata_by_doc.get(document.document_id, {}),
        )
        for document in documents
    ]


@router.post("/api/admin/documents/{doc_id}/restore", response_model=RestoreDocumentResponse)
def restore_deleted_document(
    doc_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    """管理者が論理削除済み文書を復元する。"""
    document = doc_repo.get_by_id(db=db, document_id=doc_id, include_deleted=True)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定された文書が見つかりません。",
        )
    if document.deleted_at is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="未削除の文書は復元できません。",
        )

    original_hash = doc_repo.extract_original_hash(document)
    if original_hash:
        conflict_doc = doc_repo.get_by_hash(
            db=db,
            hash_value=original_hash,
            include_deleted=False,
        )
        if conflict_doc and conflict_doc.document_id != document.document_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="同一ファイルが既に登録されているため復元できません",
            )

    doc_repo.restore(
        db=db,
        document=document,
        restored_hash_value=original_hash,
    )
    db.commit()
    logger.info(f"文書復元完了: doc_id={doc_id}, restored_by={current_user.user_id}")
    return RestoreDocumentResponse(document_id=doc_id, status=document.status)


@router.delete("/api/admin/documents/{doc_id}/purge", status_code=status.HTTP_204_NO_CONTENT)
def purge_deleted_document(
    doc_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    """
    管理者が論理削除済み文書を完全削除する。

    DB関連データはトランザクション内で明示削除し、uploads配下などの
    実ファイルも削除する。未削除文書の完全削除は拒否する。
    """
    document = doc_repo.get_by_id(db=db, document_id=doc_id, include_deleted=True)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定された文書が見つかりません。",
        )
    if document.deleted_at is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="未削除の文書は完全削除できません。",
        )

    delete_counts: dict[str, int] = {}
    try:
        delete_counts["similarity_history"] = db.execute(
            delete(SimilarityHistory).where(
                or_(
                    SimilarityHistory.source_document == doc_id,
                    SimilarityHistory.target_document == doc_id,
                )
            )
        ).rowcount or 0
        delete_counts["document_embeddings"] = db.execute(
            delete(DocumentEmbedding).where(DocumentEmbedding.document_id == doc_id)
        ).rowcount or 0
        delete_counts["document_chunks"] = db.execute(
            delete(DocumentChunk).where(DocumentChunk.document_id == doc_id)
        ).rowcount or 0
        delete_counts["static_tags"] = db.execute(
            delete(StaticTag).where(StaticTag.document_id == doc_id)
        ).rowcount or 0
        delete_counts["dynamic_tags"] = db.execute(
            delete(DynamicTag).where(DynamicTag.document_id == doc_id)
        ).rowcount or 0
        delete_counts["tasks"] = db.execute(
            delete(Task).where(Task.document_id == doc_id)
        ).rowcount or 0

        db.delete(document)
        db.flush()

        file_delete_result = _delete_uploaded_file_for_purge(document)
        db.commit()
    except OSError as exc:
        db.rollback()
        logger.error(
            "文書完全削除の実ファイル削除に失敗: doc_id=%s path=%s error=%s",
            doc_id,
            document.file_path,
            exc,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"実ファイルの削除に失敗しました: {exc}",
        ) from exc
    except Exception:
        db.rollback()
        logger.exception("文書完全削除に失敗: doc_id=%s", doc_id)
        raise

    logger.info(
        "文書完全削除完了: doc_id=%s purged_by=%s counts=%s file=%s",
        doc_id,
        current_user.user_id,
        delete_counts,
        file_delete_result,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/api/documents/{doc_id}", response_model=DocumentDetailResponse)
def get_document_detail(
    doc_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    文書詳細取得API。

    static_tags.tag_data に保存されたLLMメタデータを読み込み、
    フロントエンドが直接表示できる形で返却する。
    """
    document = doc_repo.get_by_id(db=db, document_id=doc_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定された文書が見つかりません。"
        )

    _ensure_document_access(document, current_user)
    metadata = _get_latest_metadata(db=db, document_id=doc_id)
    task = job_manager.get_task_status(db=db, document_id=doc_id)
    progress = task.progress if task else (100 if document.status == "completed" else 0)

    return _build_detail_response(document=document, metadata=metadata, progress=progress)


@router.delete("/api/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    doc_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    文書を論理削除する。

    ファイル本体、static_tags、dynamic_tags、chunks、embeddings は残し、
    deleted_at を設定して一覧・詳細・検索対象から除外する。
    """
    document = doc_repo.get_by_id(db=db, document_id=doc_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定された文書が見つかりません。"
        )

    _ensure_document_access(document, current_user)
    doc_repo.soft_delete(
        db=db,
        document=document,
        deleted_by=current_user.user_id,
    )
    db.commit()
    logger.info(f"文書論理削除完了: doc_id={doc_id}, deleted_by={current_user.user_id}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/api/documents/{doc_id}/metadata/commit", response_model=MetadataCommitResponse)
def commit_document_metadata(
    doc_id: UUID,
    commit_req: MetadataCommitRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    ユーザーが確認・編集したメタデータを確定保存する。

    保存先は既存設計に合わせて static_tags.tag_data と
    documents.suggested_filename に限定する。
    """
    document = doc_repo.get_by_id(db=db, document_id=doc_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定された文書が見つかりません。"
        )

    _ensure_document_access(document, current_user)

    metadata = _metadata_payload_to_dict(commit_req)
    static_tag = _get_latest_static_tag(db=db, document_id=doc_id)
    tag_data = json.dumps(metadata, ensure_ascii=False)

    if static_tag is None:
        static_tag = StaticTag(document_id=doc_id, tag_data=tag_data)
        db.add(static_tag)
    else:
        static_tag.tag_data = tag_data

    document.suggested_filename = commit_req.metadata.suggested_filename
    if document.status == "completed":
        document.status = "final"

    db.commit()
    db.refresh(document)

    logger.info(f"文書メタデータ確定完了: doc_id={doc_id}, status={document.status}")
    return MetadataCommitResponse(document_id=doc_id, status=document.status)


@router.post("/api/debug/ollama-test", response_model=OllamaTestResponse)
async def ollama_test(
    current_user: User = Depends(get_current_user)
):
    """
    Ollama疎通テストAPI。

    LLMServiceはJSON structured outputを強制するため、疎通確認では
    Ollamaの /api/generate を直接呼び出す。
    """
    settings = get_settings()
    url = f"{settings.OLLAMA_BASE_URL}/api/generate"
    payload = {
        "model": settings.OLLAMA_MODEL,
        "prompt": "こんにちは。日本語で短く返答してください。",
        "stream": False,
        "options": {
            "temperature": 0.2,
        },
    }

    try:
        logger.info(f"Ollama debug test start: model={settings.OLLAMA_MODEL}")
        async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0)) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
        data = response.json()
        ollama_response = data.get("response", "")
        logger.info(f"Ollama debug test response: {ollama_response[:500]}")
        return OllamaTestResponse(status="ok", response=ollama_response)
    except httpx.HTTPError as e:
        logger.error(f"Ollama debug test failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Ollama疎通テストに失敗しました: {e}"
        ) from e


@router.get("/api/documents/{doc_id}/preview")
def preview_document(
    doc_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    認証付きPDFプレビューAPI。

    iframeへ直接Authorizationヘッダーを渡せないため、フロントエンドは
    このAPIをBlobとして取得し、object URLで表示する。
    """
    document = doc_repo.get_by_id(db=db, document_id=doc_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定された文書が見つかりません。"
        )

    _ensure_document_access(document, current_user)

    if document.file_type != "application/pdf":
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="PDFプレビューはPDFファイルのみ対応しています。"
        )

    file_path = file_storage.get_file_path(document.file_path)
    return FileResponse(
        path=str(file_path),
        filename=document.file_name,
        media_type="application/pdf",
    )


@router.get("/api/documents/{doc_id}/file")
def inline_document_file(
    doc_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    認証付きファイル表示API。

    PDFや画像などブラウザで表示可能なファイルをinlineで返す。
    """
    document = doc_repo.get_by_id(db=db, document_id=doc_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定された文書が見つかりません。"
        )

    _ensure_document_access(document, current_user)
    file_path = file_storage.get_file_path(document.file_path)
    return FileResponse(
        path=str(file_path),
        filename=document.file_name,
        media_type=document.file_type or "application/octet-stream",
        headers={"Content-Disposition": f'inline; filename="{document.file_name}"'},
    )


@router.get("/api/documents/{doc_id}/preview/text", response_model=DocumentTextPreviewResponse)
def text_preview_document(
    doc_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """抽出済みチャンクからテキストプレビューを返す。"""
    document = doc_repo.get_by_id(db=db, document_id=doc_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定された文書が見つかりません。"
        )

    _ensure_document_access(document, current_user)

    from app.repositories.chunk_repository import ChunkRepository

    chunks = ChunkRepository.get_by_document_id(db=db, document_id=doc_id)
    text = "\n\n".join(chunk.content for chunk in chunks)
    return DocumentTextPreviewResponse(document_id=doc_id, text=text[:20000])


@router.get("/api/documents/{doc_id}/download")
def download_document(
    doc_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    API-08: 文書ダウンロード

    指定されたドキュメントのファイルをダウンロードする。
    一般ユーザーは自分がアップロードした文書のみダウンロード可能。

    Returns:
        FileResponse: ファイルのバイナリレスポンス
    """
    # ドキュメントの存在確認
    document = doc_repo.get_by_id(db=db, document_id=doc_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="指定された文書が見つかりません。"
        )

    _ensure_document_access(document, current_user)

    # ファイルの存在確認
    file_path = file_storage.get_file_path(document.file_path)

    return FileResponse(
        path=str(file_path),
        filename=document.file_name,
        media_type="application/octet-stream"
    )
