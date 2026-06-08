# -*- coding: utf-8 -*-
"""RAG API router."""

import json
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.document import Document
from app.models.tag import StaticTag
from app.models.user import User
from app.schemas.rag import RAGQueryRequest, RAGQueryResponse, RAGSourceResponse
from app.services.rag_service import RAGService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["RAG"])


def _latest_metadata_map(db: Session, document_ids: list[UUID]) -> dict[UUID, dict]:
    """Return latest static tag metadata for source titles."""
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
        try:
            parsed = json.loads(static_tag.tag_data or "{}")
        except json.JSONDecodeError:
            logger.warning(
                "RAG source metadata parse failed: document_id=%s",
                static_tag.document_id,
            )
            parsed = {}
        metadata_by_doc[static_tag.document_id] = parsed if isinstance(parsed, dict) else {}
    return metadata_by_doc


@router.post("/api/rag/query", response_model=RAGQueryResponse)
async def query_rag(
    request: RAGQueryRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Answer a question using active, non-deleted documents only."""
    question = request.question.strip()
    if not question:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="question は必須です。",
        )

    try:
        service = RAGService()
        service.RETRIEVAL_TOP_K = max(request.top_k * 4, request.top_k)
        service.RERANK_TOP_K = request.top_k
        rag_response = await service.answer(db=db, question=question)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("RAG query failed: user_id=%s", current_user.user_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="RAG検索に失敗しました。",
        ) from exc

    document_ids = [UUID(source.document_id) for source in rag_response.sources]
    active_docs = {
        document.document_id: document
        for document in db.execute(
            select(Document).where(
                Document.document_id.in_(document_ids),
                Document.deleted_at.is_(None),
            )
        ).scalars().all()
    }
    metadata_by_doc = _latest_metadata_map(db=db, document_ids=list(active_docs.keys()))

    sources: list[RAGSourceResponse] = []
    for source in rag_response.sources:
        document_id = UUID(source.document_id)
        document = active_docs.get(document_id)
        if document is None:
            logger.warning(
                "RAG source filtered because document is missing or deleted: document_id=%s",
                source.document_id,
            )
            continue
        metadata = metadata_by_doc.get(document_id, {})
        title = metadata.get("title")
        sources.append(
            RAGSourceResponse(
                document_id=document_id,
                chunk_id=UUID(source.chunk_id),
                title=title if isinstance(title, str) and title.strip() else document.file_name,
                content=source.content,
                score=source.rerank_score if source.rerank_score is not None else source.score,
            )
        )

    return RAGQueryResponse(answer=rag_response.answer, sources=sources)
