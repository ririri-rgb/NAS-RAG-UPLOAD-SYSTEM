"""
job_manager.py - バックグラウンドジョブ管理サービス

FastAPI BackgroundTasks ベースの非同期ジョブ実行基盤。
Celery/Redis を使用せず、FastAPI 標準機能のみで実現する。

Phase2-1:
- Docling / EasyOCR によるテキスト抽出
- TextNormalizer によるテキスト正規化
- ChunkingService によるチャンク分割
- チャンクをDBに保存（document_chunks テーブル）

Phase2-2:
- チャンクの Embedding 生成（bge-m3）
- document_chunks.embedding カラムの更新
- Mean Pooling による文書ベクトル生成・保存

Phase2-3 更新:
- DocumentMetadataService によるメタデータ一括生成（Ollama qwen3:14b）
- FilenameGenerationService によるファイル名推論
- 生成メタデータのDB保存（static_tags, dynamic_tags）
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.task import Task
from app.repositories.task_repository import TaskRepository

logger = logging.getLogger(__name__)


class JobManager:
    """
    バックグラウンドジョブの登録・実行・状態管理を行うマネージャクラス。

    implementation_plan_v3.md の Phase1 要件:
    - FastAPI BackgroundTasks ベースのジョブ実行基盤
    - TaskStatus管理
    - 処理キュー管理
    - 処理状態取得機能

    Phase2-1 拡張:
    - 文書前処理パイプライン（テキスト抽出 → 正規化 → チャンク分割 → DB保存）
    """

    def __init__(self):
        """タスクリポジトリの初期化"""
        self.task_repo = TaskRepository()

    def register_job(self, db: Session, document_id: UUID, task_type: str = "document_analysis") -> Task:
        """
        新しいジョブをDBに登録する。

        ジョブの初期状態は 'pending'。
        API-02（文書解析開始）から呼び出される。

        Args:
            db: データベースセッション
            document_id: 解析対象の文書ID
            task_type: タスク種別（デフォルト: document_analysis）

        Returns:
            作成されたTaskオブジェクト
        """
        task = self.task_repo.create(db=db, document_id=document_id, task_type=task_type)
        logger.info(f"ジョブ登録完了: task_id={task.id}, document_id={document_id}, type={task_type}")
        return task

    async def execute_document_analysis(self, db_session_factory, task_id: UUID, document_id: UUID):
        """
        文書解析パイプラインを実行する。

        Phase2-1 パイプライン:
        1. [0%]   ステータスを 'processing' に更新
        2. [10%]  ドキュメント情報を取得
        3. [30%]  テキスト抽出（Docling / EasyOCR）
        4. [60%]  テキスト正規化
        5. [80%]  チャンク分割
        6. [90%]  チャンクをDBに保存
        7. [100%] 完了

        ※ Embedding生成は行わない（Phase2-2で実装）
        ※ LLM呼び出しは行わない（Phase2-3で実装）

        Args:
            db_session_factory: セッションファクトリ（BackgroundTask内で新しいセッションを生成するため）
            task_id: タスクID
            document_id: 文書ID
        """
        logger.info(f"文書解析パイプライン開始: task_id={task_id}, document_id={document_id}")

        try:
            # -------------------------------------------------------
            # Step 1: ステータスを 'processing' に更新 (0%)
            # -------------------------------------------------------
            self._update_task_progress(db_session_factory, task_id, "processing", 0)

            # -------------------------------------------------------
            # Step 2: ドキュメント情報を取得 (10%)
            # -------------------------------------------------------
            from app.repositories.document_repository import DocumentRepository
            doc_repo = DocumentRepository()

            with db_session_factory() as db:
                doc = doc_repo.get_by_id(db=db, document_id=document_id)
                if doc is None:
                    raise ValueError(f"ドキュメントが見つかりません: {document_id}")
                file_path = doc.file_path
                mime_type = doc.file_type or "application/octet-stream"

            self._update_task_progress(db_session_factory, task_id, "processing", 10)

            # -------------------------------------------------------
            # Step 3: テキスト抽出 (30%)
            # Docling / EasyOCR によるテキスト抽出
            # -------------------------------------------------------
            from app.services.document_parser import DocumentParserService
            parser = DocumentParserService()
            file_type = parser.get_file_type_label(mime_type, file_path)
            # MIMEと拡張子のどちらかで画像と判定できれば、必ず画像専用パイプラインへ送る。
            original_filename = ""
            try:
                with db_session_factory() as db:
                    doc_for_type = doc_repo.get_by_id(db=db, document_id=document_id)
                    original_filename = doc_for_type.file_name if doc_for_type else ""
            except Exception:
                original_filename = ""

            original_file_type = parser.get_file_type_label(mime_type, original_filename)
            if original_file_type == "image":
                file_type = "image"
            is_image_file = file_type == "image"
            if is_image_file:
                logger.info("image file detected")

            logger.info(f"text extraction start: file_type={file_type}")
            try:
                extracted_text = parser.parse_document(
                    file_path=file_path,
                    mime_type=mime_type
                )
            except Exception:
                if not is_image_file:
                    raise
                logger.warning(
                    f"画像OCRに失敗しました。Vision/fallback処理へ進みます: "
                    f"document_id={document_id}",
                    exc_info=True,
                )
                extracted_text = ""
            logger.info(f"text extraction complete: file_type={file_type} chars={len(extracted_text)}")
            if is_image_file:
                logger.info(f"ocr text chars={len(extracted_text)}")

            self._update_task_progress(db_session_factory, task_id, "processing", 30)

            if not extracted_text or not extracted_text.strip():
                logger.warning(
                    f"テキスト抽出結果が空です: document_id={document_id}, "
                    f"file_path={file_path}"
                )
                # テキストが空でもエラーにはせず、空のチャンクとして処理を続行
                extracted_text = ""

            # -------------------------------------------------------
            # Step 4: テキスト正規化 (60%)
            # ※ parse_document 内で既に正規化済みだが、
            #    明示的にステータスを更新するためのステップ
            # -------------------------------------------------------
            self._update_task_progress(db_session_factory, task_id, "processing", 60)

            # -------------------------------------------------------
            # Step 5: チャンク分割 (80%)
            # AI設計書 §6: Chunk Size=500, Overlap=100
            # -------------------------------------------------------
            from app.services.chunking_service import ChunkingService
            chunking_service = ChunkingService()

            chunks = chunking_service.chunk_text(extracted_text)

            logger.info(
                f"チャンク分割完了: document_id={document_id}, "
                f"チャンク数={len(chunks)}"
            )

            self._update_task_progress(db_session_factory, task_id, "processing", 70)

            # -------------------------------------------------------
            # Step 6: チャンクをDBに保存 (75%)
            # document_chunks テーブルに保存
            # -------------------------------------------------------
            from app.repositories.chunk_repository import ChunkRepository
            chunk_repo = ChunkRepository()

            saved_chunk_ids = []
            with db_session_factory() as db:
                # 既存のチャンクがあれば削除（再解析時の冪等性確保）
                deleted_count = chunk_repo.delete_by_document_id(db=db, document_id=document_id)
                if deleted_count > 0:
                    logger.info(f"既存チャンクを削除: document_id={document_id}, 件数={deleted_count}")

                # 既存の文書ベクトルも削除（冪等性確保）
                from app.repositories.vector_repository import VectorRepository
                vector_repo = VectorRepository()
                vector_repo.delete_document_embedding(db=db, document_id=document_id)

                # 新しいチャンクを一括保存
                if chunks:
                    saved_chunks = chunk_repo.create_bulk(
                        db=db,
                        document_id=document_id,
                        chunks=chunks
                    )
                    saved_chunk_ids = [c.id for c in saved_chunks]
                    logger.info(f"チャンク保存完了: document_id={document_id}, 保存数={len(saved_chunks)}")

                db.commit()

            self._update_task_progress(db_session_factory, task_id, "processing", 75)

            # -------------------------------------------------------
            # Step 7: Embedding 生成 (90%)
            # Phase2-2: bge-m3 によるチャンクベクトル化 + Mean Pooling
            # -------------------------------------------------------
            embedding_count = 0
            if chunks and saved_chunk_ids:
                from app.services.embedding_service import EmbeddingService
                embedding_service = EmbeddingService()

                # チャンクテキスト群をベクトル化
                chunk_embeddings = embedding_service.encode(chunks)
                embedding_count = len(chunk_embeddings)

                logger.info(
                    f"Embedding生成完了: document_id={document_id}, "
                    f"チャンク数={embedding_count}, "
                    f"次元数={chunk_embeddings.shape[1]}"
                )

                with db_session_factory() as db:
                    # チャンクの embedding カラムを更新
                    vector_repo = VectorRepository()
                    updated = vector_repo.update_chunk_embeddings(
                        db=db,
                        chunk_ids=saved_chunk_ids,
                        embeddings=chunk_embeddings.tolist(),
                    )
                    logger.info(f"チャンクEmbedding更新: {updated}件")

                    # Mean Pooling で文書全体のベクトルを算出・保存
                    mean_vector = embedding_service.mean_pooling(chunk_embeddings)
                    vector_repo.upsert_document_embedding(
                        db=db,
                        document_id=document_id,
                        embedding=mean_vector.tolist(),
                    )
                    logger.info(f"文書ベクトル(Mean Pooling)保存完了: document_id={document_id}")

                    db.commit()

            self._update_task_progress(db_session_factory, task_id, "processing", 85)

            # -------------------------------------------------------
            # Step 8: LLM メタデータ生成 (93%)
            # Phase2-3: Ollama qwen3:14b によるメタデータ・ファイル名生成
            # -------------------------------------------------------
            metadata_dict = {}
            suggested_filename = None
            try:
                from app.services.document_metadata_service import DocumentMetadataService
                from app.services.filename_generation_service import FilenameGenerationService
                from app.services.llm_service import LLMService
                from app.core.config import get_settings
                import os

                settings = get_settings()
                filename_llm_service = None
                if file_type == "xlsx":
                    filename_llm_service = LLMService(
                        read_timeout=getattr(settings, "LLM_TIMEOUT_XLSX", 90.0),
                        max_retries=1,
                    )

                filename_service = FilenameGenerationService(
                    llm_service=filename_llm_service,
                    db_session_factory=db_session_factory,
                )
                metadata_service = None

                # メタデータ一括生成
                logger.info("summary generation start")
                if is_image_file:
                    from app.services.image_metadata_service import ImageMetadataService

                    image_metadata_service = ImageMetadataService()
                    image_result = await image_metadata_service.generate_image_metadata(
                        image_path=file_path,
                        ocr_text=extracted_text,
                    )
                    metadata = image_result.metadata
                    metadata_dict = metadata.model_dump()
                    metadata_dict["llm"] = {
                        "metadata_model": image_result.metadata_model,
                        "vision_model": image_result.vision_model,
                    }
                    metadata_dict["image_description_fallback_used"] = image_result.used_fallback
                    logger.info(f"image metadata model={image_result.metadata_model}")
                else:
                    metadata_service = DocumentMetadataService(
                        db_session_factory=db_session_factory,
                    )
                    metadata = await metadata_service.generate_metadata(chunks)
                    metadata_dict = metadata.model_dump()
                # metadata_version をシステム内部で付与
                metadata_dict["metadata_version"] = DocumentMetadataService.METADATA_VERSION
                logger.info("summary generation complete")

                logger.info(
                    f"メタデータ生成完了: document_id={document_id}, "
                    f"title={metadata.title[:30]}"
                )

                # ファイル名生成
                with db_session_factory() as db:
                    doc = doc_repo.get_by_id(db=db, document_id=document_id)
                    original_ext = os.path.splitext(doc.file_name)[1] if doc else ".pdf"

                head_text = chunks[0] if chunks else ""
                suggested_filename = await filename_service.generate_filename(
                    metadata=metadata,
                    head_text=head_text,
                    original_extension=original_ext,
                )
                logger.info(f"filename generation model={filename_service.llm_service.model}")
                logger.info(f"ファイル名生成完了: {suggested_filename}")

                if metadata_service is not None:
                    enhanced_metadata = metadata_service.enhance_fallback_with_filename(
                        metadata,
                        suggested_filename=suggested_filename,
                        text=head_text,
                    )
                    if enhanced_metadata != metadata:
                        metadata = enhanced_metadata
                        metadata_dict = metadata.model_dump()
                        metadata_dict["metadata_version"] = DocumentMetadataService.METADATA_VERSION
                        metadata_dict["fallback_enhanced_with_filename"] = True

                # メタデータをDBに保存（static_tags + dynamic_tags）
                logger.info("tag generation start")
                with db_session_factory() as db:
                    from app.models.tag import StaticTag, DynamicTag

                    # StaticTag: メタデータ全体をJSONとして保存
                    static_tag = StaticTag(
                        document_id=document_id,
                        tag_data=json.dumps(metadata_dict, ensure_ascii=False),
                    )
                    db.add(static_tag)

                    # DynamicTag: 主要な不変タグを個別レコードとして保存
                    tag_pairs = [
                        ("title", metadata.title),
                        ("department", metadata.department),
                        ("document_type", metadata.document_type),
                        ("business_category", metadata.business_category),
                        ("confidentiality", metadata.confidentiality),
                    ]
                    for tag_name, tag_value in tag_pairs:
                        if tag_value:
                            db.add(DynamicTag(
                                document_id=document_id,
                                tag_name=tag_name,
                                tag_value=tag_value,
                                created_by="llm",
                                version="v1",
                                approval_status="pending",
                            ))

                    # suggested_filename を Document に更新
                    if suggested_filename:
                        doc = doc_repo.get_by_id(db=db, document_id=document_id)
                        if doc:
                            doc.suggested_filename = suggested_filename

                    db.commit()
                    logger.info(f"LLMメタデータをDBに保存完了: document_id={document_id}")
                logger.info("tag generation complete")

            except Exception as llm_error:
                # LLM処理のエラーはパイプライン全体をクラッシュさせない
                logger.error(
                    f"LLMメタデータ生成エラー（継続）: document_id={document_id}, "
                    f"error={llm_error}"
                )

            self._update_task_progress(db_session_factory, task_id, "processing", 93)

            # -------------------------------------------------------
            # Step 9: 完了 (100%)
            # -------------------------------------------------------
            result_data = {
                "message": "文書解析が正常に完了しました",
                "extracted_chars": len(extracted_text),
                "chunk_count": len(chunks),
                "embedding_count": embedding_count,
                "metadata_generated": bool(metadata_dict),
                "suggested_filename": suggested_filename,
                "chunk_size": chunking_service.config.chunk_size,
                "overlap": chunking_service.config.overlap,
            }

            with db_session_factory() as db:
                task = self.task_repo.get_by_id(db=db, task_id=task_id)
                if task:
                    self.task_repo.update_status(
                        db=db,
                        task=task,
                        status="completed",
                        progress=100,
                        result=json.dumps(result_data, ensure_ascii=False)
                    )
                    db.commit()

                # ドキュメントのステータスを更新
                # ※ Phase2-2/2-3 がない場合は 'completed' とするが、
                #    将来的にはパイプライン全体の完了を待つ形にする
                doc = doc_repo.get_by_id(db=db, document_id=document_id)
                if doc:
                    doc_repo.update_status(db=db, document=doc, status="completed")
                    db.commit()

            logger.info("document processing complete")
            logger.info(f"文書解析パイプライン完了: task_id={task_id}, document_id={document_id}")

        except Exception as e:
            # エラー発生時はステータスを 'failed' に更新
            logger.error(f"文書解析パイプラインエラー: task_id={task_id}, error={e}")
            try:
                with db_session_factory() as db:
                    task = self.task_repo.get_by_id(db=db, task_id=task_id)
                    if task:
                        self.task_repo.update_status(
                            db=db,
                            task=task,
                            status="failed",
                            error_message=str(e)
                        )
                        db.commit()

                    from app.repositories.document_repository import DocumentRepository
                    doc_repo = DocumentRepository()
                    doc = doc_repo.get_by_id(db=db, document_id=document_id)
                    if doc:
                        doc_repo.update_status(db=db, document=doc, status="error", error_message=str(e))
                        db.commit()
            except Exception as inner_e:
                logger.error(f"エラーステータス更新にも失敗: {inner_e}")

    # ---------------------------------------------------------------
    # レガシー互換: モック解析処理（Phase1テスト用に残す）
    # ---------------------------------------------------------------
    async def execute_mock_analysis(self, db_session_factory, task_id: UUID, document_id: UUID):
        """
        モック解析処理を実行する。

        Phase1 のテスト用に残しているレガシーメソッド。
        Phase2-1 以降は execute_document_analysis() を使用すること。

        Args:
            db_session_factory: セッションファクトリ
            task_id: タスクID
            document_id: 文書ID
        """
        logger.info(f"モック解析処理開始: task_id={task_id}, document_id={document_id}")

        try:
            # ステータスを 'processing' に更新
            self._update_task_progress(db_session_factory, task_id, "processing", 0)

            # モック処理: 段階的にプログレスを更新
            progress_steps = [25, 50, 75, 100]
            for progress in progress_steps:
                await asyncio.sleep(1)  # モック処理時間（各ステップ1秒）
                self._update_task_progress(db_session_factory, task_id, "processing", progress)

            # 処理完了
            with db_session_factory() as db:
                task = self.task_repo.get_by_id(db=db, task_id=task_id)
                if task:
                    self.task_repo.update_status(
                        db=db,
                        task=task,
                        status="completed",
                        progress=100,
                        result='{"message": "モック解析が正常に完了しました"}'
                    )
                    db.commit()

                # ドキュメントのステータスも更新
                from app.repositories.document_repository import DocumentRepository
                doc_repo = DocumentRepository()
                doc = doc_repo.get_by_id(db=db, document_id=document_id)
                if doc:
                    doc_repo.update_status(db=db, document=doc, status="completed")
                    db.commit()

            logger.info(f"モック解析処理完了: task_id={task_id}")

        except Exception as e:
            logger.error(f"モック解析処理エラー: task_id={task_id}, error={e}")
            try:
                with db_session_factory() as db:
                    task = self.task_repo.get_by_id(db=db, task_id=task_id)
                    if task:
                        self.task_repo.update_status(
                            db=db, task=task, status="failed", error_message=str(e)
                        )
                        db.commit()
            except Exception as inner_e:
                logger.error(f"エラーステータス更新にも失敗: {inner_e}")

    def get_task_status(self, db: Session, document_id: UUID) -> Task | None:
        """
        指定された文書の最新タスクステータスを取得する。

        API-06（処理ステータス取得）から呼び出される。

        Args:
            db: データベースセッション
            document_id: 文書ID

        Returns:
            最新のTaskオブジェクト、存在しない場合はNone
        """
        return self.task_repo.get_latest_by_document_id(db=db, document_id=document_id)

    def _update_task_progress(
        self,
        db_session_factory,
        task_id: UUID,
        status: str,
        progress: int
    ):
        """
        タスクの進捗状況を更新するヘルパーメソッド。

        BackgroundTask 内ではリクエストスコープのDBセッションが
        使えないため、都度新しいセッションを生成して更新する。

        Args:
            db_session_factory: セッションファクトリ
            task_id: タスクID
            status: ステータス文字列
            progress: 進捗率（0-100）
        """
        with db_session_factory() as db:
            task = self.task_repo.get_by_id(db=db, task_id=task_id)
            if task:
                self.task_repo.update_status(
                    db=db, task=task, status=status, progress=progress
                )
                db.commit()
