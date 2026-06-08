# -*- coding: utf-8 -*-
"""RAG API request/response schemas."""

from uuid import UUID

from pydantic import BaseModel, Field


class RAGQueryRequest(BaseModel):
    """RAG query request."""

    question: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)


class RAGSourceResponse(BaseModel):
    """Source chunk returned by the RAG API."""

    document_id: UUID
    chunk_id: UUID
    title: str | None = None
    content: str
    score: float


class RAGQueryResponse(BaseModel):
    """RAG answer response."""

    answer: str
    sources: list[RAGSourceResponse] = Field(default_factory=list)
