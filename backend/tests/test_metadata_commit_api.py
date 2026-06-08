# -*- coding: utf-8 -*-
"""
Metadata Commit API のテスト。

実HTTPルートを TestClient で呼び、static_tags.tag_data と
documents.suggested_filename の更新を検証する。
"""

import asyncio
import json
import uuid
from collections.abc import Generator
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_current_user
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.document import Document
from app.models.chunk import DocumentChunk
from app.models.document_embedding import DocumentEmbedding
from app.models.similarity_history import SimilarityHistory
from app.models.tag import DynamicTag, StaticTag
from app.models.task import Task
from app.models.user import User
from app.api.routers.documents import _detect_upload_mime


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def current_user() -> User:
    return User(
        user_id=uuid.uuid4(),
        email="admin@example.com",
        username="admin",
        hashed_password="dummy",
        role="admin",
        is_active=True,
    )


@pytest.fixture()
def client(db_session: Session, current_user: User) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    def override_get_current_user() -> User:
        return current_user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


@pytest.fixture()
def document(db_session: Session, current_user: User) -> Document:
    doc = Document(
        file_name="sample.pdf",
        file_path="/tmp/sample.pdf",
        file_size=1234,
        file_type="application/pdf",
        hash_value=str(uuid.uuid4()),
        status="completed",
        user_id=current_user.user_id,
    )
    db_session.add(doc)
    db_session.commit()
    db_session.refresh(doc)
    return doc


def _commit_payload(**overrides) -> dict:
    metadata = {
        "selected_title": "確定タイトル",
        "summary": "確定済みの要約です。",
        "department": "品質保証部",
        "document_type": "報告書",
        "keywords": ["品質", "月次"],
        "entities": [{"name": "製品A", "entity_type": "product"}],
        "project_names": ["品質改善"],
        "customer_names": ["A社"],
        "products_or_equipments": ["製品A"],
        "suggested_filename": "confirmed_filename.pdf",
    }
    metadata.update(overrides)
    return {"metadata": metadata}


def test_commit_metadata_success_updates_db(
    client: TestClient,
    db_session: Session,
    document: Document,
) -> None:
    response = client.put(
        f"/api/documents/{document.document_id}/metadata/commit",
        json=_commit_payload(),
    )

    assert response.status_code == 200
    assert response.json() == {
        "document_id": str(document.document_id),
        "status": "final",
    }

    db_session.refresh(document)
    assert document.status == "final"
    assert document.suggested_filename == "confirmed_filename.pdf"

    static_tag = db_session.execute(
        select(StaticTag).where(StaticTag.document_id == document.document_id)
    ).scalars().one()
    tag_data = json.loads(static_tag.tag_data)
    assert tag_data["title"] == "確定タイトル"
    assert tag_data["summary"] == "確定済みの要約です。"
    assert tag_data["keywords"] == ["品質", "月次"]
    assert tag_data["entities"] == [{"name": "製品A", "entity_type": "product"}]


def test_commit_metadata_updates_existing_static_tag(
    client: TestClient,
    db_session: Session,
    document: Document,
) -> None:
    existing = StaticTag(
        document_id=document.document_id,
        tag_data=json.dumps({"title": "旧タイトル"}, ensure_ascii=False),
    )
    db_session.add(existing)
    db_session.commit()

    response = client.put(
        f"/api/documents/{document.document_id}/metadata/commit",
        json=_commit_payload(selected_title="新タイトル", suggested_filename="new.pdf"),
    )

    assert response.status_code == 200
    db_session.refresh(existing)
    db_session.refresh(document)
    assert json.loads(existing.tag_data)["title"] == "新タイトル"
    assert document.suggested_filename == "new.pdf"


def test_commit_metadata_returns_404_for_missing_document(client: TestClient) -> None:
    missing_id = uuid.uuid4()
    response = client.put(
        f"/api/documents/{missing_id}/metadata/commit",
        json=_commit_payload(),
    )

    assert response.status_code == 404


def test_commit_metadata_returns_422_for_invalid_payload(
    client: TestClient,
    document: Document,
) -> None:
    response = client.put(
        f"/api/documents/{document.document_id}/metadata/commit",
        json={"metadata": {"summary": "タイトルがありません"}},
    )

    assert response.status_code == 422


def test_get_document_detail_returns_committed_metadata(
    client: TestClient,
    document: Document,
) -> None:
    commit_response = client.put(
        f"/api/documents/{document.document_id}/metadata/commit",
        json=_commit_payload(selected_title="GET確認タイトル"),
    )
    assert commit_response.status_code == 200

    detail_response = client.get(f"/api/documents/{document.document_id}")

    assert detail_response.status_code == 200
    body = detail_response.json()
    assert body["title"] == "GET確認タイトル"
    assert body["summary"] == "確定済みの要約です。"
    assert body["suggested_filename"] == "confirmed_filename.pdf"
    assert body["metadata_json"]["products_or_equipments"] == ["製品A"]


def test_list_documents_returns_metadata_fields(
    client: TestClient,
    db_session: Session,
    document: Document,
) -> None:
    document.suggested_filename = "list_suggested.pdf"
    db_session.add(
        StaticTag(
            document_id=document.document_id,
            tag_data=json.dumps(
                {
                    "title": "一覧タイトル",
                    "summary": "一覧用の実データ要約です。",
                    "department": "品質保証部",
                    "document_type": "報告書",
                    "keywords": ["品質", "一覧"],
                    "customer_names": ["A社"],
                    "project_names": ["一覧改善"],
                },
                ensure_ascii=False,
            ),
        )
    )
    db_session.commit()

    response = client.get("/api/documents")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    item = body[0]
    assert item["document_id"] == str(document.document_id)
    assert item["title"] == "一覧タイトル"
    assert item["summary"] == "一覧用の実データ要約です。"
    assert item["department"] == "品質保証部"
    assert item["document_type"] == "報告書"
    assert item["suggested_filename"] == "list_suggested.pdf"
    assert item["keywords"] == ["品質", "一覧"]
    assert item["customer_names"] == ["A社"]
    assert item["project_names"] == ["一覧改善"]


def test_list_documents_pagination(
    client: TestClient,
    db_session: Session,
    current_user: User,
) -> None:
    for index in range(3):
        doc = Document(
            file_name=f"sample-{index}.pdf",
            file_path=f"/tmp/sample-{index}.pdf",
            file_size=100 + index,
            file_type="application/pdf",
            hash_value=str(uuid.uuid4()),
            status="completed",
            user_id=current_user.user_id,
        )
        db_session.add(doc)
    db_session.commit()

    response = client.get("/api/documents", params={"page": 1, "limit": 2})

    assert response.status_code == 200
    assert len(response.json()) == 2


def test_list_documents_without_metadata_does_not_500(
    client: TestClient,
    document: Document,
) -> None:
    response = client.get("/api/documents")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    item = body[0]
    assert item["document_id"] == str(document.document_id)
    assert item["title"] is None
    assert item["summary"] is None
    assert item["suggested_filename"] is None
    assert item["keywords"] == []


def test_delete_document_success_sets_deleted_at(
    client: TestClient,
    db_session: Session,
    document: Document,
    current_user: User,
) -> None:
    original_hash = document.hash_value

    response = client.delete(f"/api/documents/{document.document_id}")

    assert response.status_code == 204
    db_session.refresh(document)
    assert document.deleted_at is not None
    assert document.deleted_by == current_user.user_id
    assert document.hash_value == f"deleted:{document.document_id}:{original_hash}"


def test_deleted_document_is_hidden_from_list_and_detail(
    client: TestClient,
    db_session: Session,
    document: Document,
) -> None:
    document.deleted_at = datetime.now(timezone.utc)
    db_session.commit()

    list_response = client.get("/api/documents")
    detail_response = client.get(f"/api/documents/{document.document_id}")

    assert list_response.status_code == 200
    assert list_response.json() == []
    assert detail_response.status_code == 404


def test_delete_missing_document_returns_404(client: TestClient) -> None:
    response = client.delete(f"/api/documents/{uuid.uuid4()}")

    assert response.status_code == 404


def test_commit_deleted_document_returns_404(
    client: TestClient,
    db_session: Session,
    document: Document,
) -> None:
    document.deleted_at = datetime.now(timezone.utc)
    db_session.commit()

    response = client.put(
        f"/api/documents/{document.document_id}/metadata/commit",
        json=_commit_payload(),
    )

    assert response.status_code == 404


def test_status_file_and_preview_deleted_document_return_404(
    client: TestClient,
    db_session: Session,
    document: Document,
) -> None:
    document.deleted_at = datetime.now(timezone.utc)
    db_session.commit()

    endpoints = [
        f"/api/status/{document.document_id}",
        f"/api/documents/{document.document_id}/file",
        f"/api/documents/{document.document_id}/preview",
        f"/api/documents/{document.document_id}/preview/text",
    ]

    for endpoint in endpoints:
        response = client.get(endpoint)
        assert response.status_code == 404


def test_admin_can_list_deleted_documents(
    client: TestClient,
    db_session: Session,
    document: Document,
    current_user: User,
) -> None:
    deleted_at = datetime.now(timezone.utc)
    document.deleted_at = deleted_at
    document.deleted_by = current_user.user_id
    document.suggested_filename = "deleted_suggested.pdf"
    db_session.add(
        StaticTag(
            document_id=document.document_id,
            tag_data=json.dumps(
                {
                    "title": "削除済み文書",
                    "summary": "削除済み一覧用の要約です。",
                    "department": "管理部",
                    "document_type": "報告書",
                },
                ensure_ascii=False,
            ),
        )
    )
    db_session.commit()

    response = client.get("/api/admin/documents/deleted", params={"page": 1, "limit": 20})

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    item = body[0]
    assert item["document_id"] == str(document.document_id)
    assert item["title"] == "削除済み文書"
    assert item["summary"] == "削除済み一覧用の要約です。"
    assert item["suggested_filename"] == "deleted_suggested.pdf"
    assert item["deleted_at"] is not None
    assert item["deleted_by"] == str(current_user.user_id)


def test_user_cannot_list_deleted_documents(
    client: TestClient,
    current_user: User,
) -> None:
    current_user.role = "user"

    response = client.get("/api/admin/documents/deleted")

    assert response.status_code == 403


def test_admin_can_restore_deleted_document(
    client: TestClient,
    db_session: Session,
    document: Document,
    current_user: User,
) -> None:
    original_hash = document.hash_value
    document.deleted_at = datetime.now(timezone.utc)
    document.deleted_by = current_user.user_id
    document.hash_value = f"deleted:{document.document_id}:{original_hash}"
    db_session.commit()

    response = client.post(f"/api/admin/documents/{document.document_id}/restore")

    assert response.status_code == 200
    assert response.json() == {
        "document_id": str(document.document_id),
        "status": "completed",
    }
    db_session.refresh(document)
    assert document.deleted_at is None
    assert document.deleted_by is None
    assert document.hash_value == original_hash


def test_restored_document_returns_to_list_and_detail(
    client: TestClient,
    db_session: Session,
    document: Document,
) -> None:
    original_hash = document.hash_value
    document.deleted_at = datetime.now(timezone.utc)
    document.hash_value = f"deleted:{document.document_id}:{original_hash}"
    db_session.commit()

    restore_response = client.post(f"/api/admin/documents/{document.document_id}/restore")
    list_response = client.get("/api/documents")
    detail_response = client.get(f"/api/documents/{document.document_id}")

    assert restore_response.status_code == 200
    assert list_response.status_code == 200
    assert [item["document_id"] for item in list_response.json()] == [str(document.document_id)]
    assert detail_response.status_code == 200
    assert detail_response.json()["id"] == str(document.document_id)


def test_restore_missing_document_returns_404(client: TestClient) -> None:
    response = client.post(f"/api/admin/documents/{uuid.uuid4()}/restore")

    assert response.status_code == 404


def test_restore_active_document_returns_409(
    client: TestClient,
    document: Document,
) -> None:
    response = client.post(f"/api/admin/documents/{document.document_id}/restore")

    assert response.status_code == 409


def test_restore_hash_conflict_returns_409(
    client: TestClient,
    db_session: Session,
    document: Document,
    current_user: User,
) -> None:
    original_hash = document.hash_value
    document.deleted_at = datetime.now(timezone.utc)
    document.hash_value = f"deleted:{document.document_id}:{original_hash}"
    active_doc = Document(
        file_name="same-file.pdf",
        file_path="/tmp/same-file.pdf",
        file_size=100,
        file_type="application/pdf",
        hash_value=original_hash,
        status="completed",
        user_id=current_user.user_id,
    )
    db_session.add(active_doc)
    db_session.commit()

    response = client.post(f"/api/admin/documents/{document.document_id}/restore")

    assert response.status_code == 409
    assert response.json()["detail"] == "同一ファイルが既に登録されているため復元できません"


def test_admin_can_purge_deleted_document_and_related_data(
    client: TestClient,
    db_session: Session,
    document: Document,
    tmp_path: Path,
) -> None:
    document_dir = tmp_path / str(document.document_id)
    document_dir.mkdir()
    file_path = document_dir / "sample.pdf"
    file_path.write_bytes(b"%PDF-1.4 test")
    document.file_path = str(file_path)
    document.deleted_at = datetime.now(timezone.utc)

    other_doc = Document(
        file_name="other.pdf",
        file_path="/tmp/other.pdf",
        file_size=100,
        file_type="application/pdf",
        hash_value=str(uuid.uuid4()),
        status="completed",
    )
    db_session.add(other_doc)
    db_session.flush()
    db_session.add_all([
        StaticTag(document_id=document.document_id, tag_data="{}"),
        DynamicTag(
            document_id=document.document_id,
            tag_name="keyword",
            tag_value="purge",
        ),
        DocumentChunk(
            document_id=document.document_id,
            chunk_index=0,
            content="purge target chunk",
        ),
        DocumentEmbedding(
            document_id=document.document_id,
            embedding=[0.1] * 1024,
        ),
        Task(document_id=document.document_id, task_type="document_analysis"),
        SimilarityHistory(
            source_document=document.document_id,
            target_document=other_doc.document_id,
            final_score=0.9,
        ),
    ])
    db_session.commit()

    response = client.delete(f"/api/admin/documents/{document.document_id}/purge")

    assert response.status_code == 204
    assert not file_path.exists()
    assert not document_dir.exists()
    assert db_session.get(Document, document.document_id) is None
    assert db_session.execute(
        select(StaticTag).where(StaticTag.document_id == document.document_id)
    ).scalars().all() == []
    assert db_session.execute(
        select(DynamicTag).where(DynamicTag.document_id == document.document_id)
    ).scalars().all() == []
    assert db_session.execute(
        select(DocumentChunk).where(DocumentChunk.document_id == document.document_id)
    ).scalars().all() == []
    assert db_session.execute(
        select(DocumentEmbedding).where(DocumentEmbedding.document_id == document.document_id)
    ).scalars().all() == []
    assert db_session.execute(
        select(Task).where(Task.document_id == document.document_id)
    ).scalars().all() == []
    assert db_session.execute(select(SimilarityHistory)).scalars().all() == []


def test_user_cannot_purge_deleted_document(
    client: TestClient,
    db_session: Session,
    document: Document,
    current_user: User,
) -> None:
    current_user.role = "user"
    document.deleted_at = datetime.now(timezone.utc)
    db_session.commit()

    response = client.delete(f"/api/admin/documents/{document.document_id}/purge")

    assert response.status_code == 403


def test_purge_active_document_returns_409(
    client: TestClient,
    document: Document,
) -> None:
    response = client.delete(f"/api/admin/documents/{document.document_id}/purge")

    assert response.status_code == 409


def test_purge_missing_document_returns_404(client: TestClient) -> None:
    response = client.delete(f"/api/admin/documents/{uuid.uuid4()}/purge")

    assert response.status_code == 404


def test_purged_document_is_absent_from_detail_and_deleted_list(
    client: TestClient,
    db_session: Session,
    document: Document,
    tmp_path: Path,
) -> None:
    file_path = tmp_path / "sample.pdf"
    file_path.write_bytes(b"%PDF-1.4 test")
    document.file_path = str(file_path)
    document.deleted_at = datetime.now(timezone.utc)
    db_session.commit()

    purge_response = client.delete(f"/api/admin/documents/{document.document_id}/purge")
    detail_response = client.get(f"/api/documents/{document.document_id}")
    deleted_list_response = client.get("/api/admin/documents/deleted")

    assert purge_response.status_code == 204
    assert detail_response.status_code == 404
    assert deleted_list_response.status_code == 200
    assert deleted_list_response.json() == []


def test_rag_query_api_filters_deleted_sources(
    client: TestClient,
    db_session: Session,
    document: Document,
    current_user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deleted_doc = Document(
        file_name="deleted.pdf",
        file_path="/tmp/deleted.pdf",
        file_size=100,
        file_type="application/pdf",
        hash_value=str(uuid.uuid4()),
        status="completed",
        user_id=current_user.user_id,
        deleted_at=datetime.now(timezone.utc),
    )
    db_session.add(deleted_doc)
    db_session.flush()
    active_chunk = DocumentChunk(
        document_id=document.document_id,
        chunk_index=0,
        content="未削除のRAG根拠",
    )
    deleted_chunk = DocumentChunk(
        document_id=deleted_doc.document_id,
        chunk_index=0,
        content="削除済みのRAG根拠",
    )
    db_session.add_all([
        active_chunk,
        deleted_chunk,
        StaticTag(
            document_id=document.document_id,
            tag_data=json.dumps({"title": "未削除タイトル"}, ensure_ascii=False),
        ),
    ])
    db_session.commit()

    from app.services.rag_service import RAGResponse, SearchResult, RAGService

    async def fake_answer(self, db: Session, question: str):
        return RAGResponse(
            answer="回答",
            sources=[
                SearchResult(
                    chunk_id=str(active_chunk.id),
                    document_id=str(document.document_id),
                    content=active_chunk.content,
                    score=0.8,
                ),
                SearchResult(
                    chunk_id=str(deleted_chunk.id),
                    document_id=str(deleted_doc.document_id),
                    content=deleted_chunk.content,
                    score=0.9,
                ),
            ],
        )

    monkeypatch.setattr(RAGService, "answer", fake_answer)

    response = client.post("/api/rag/query", json={"question": "RAG確認", "top_k": 5})

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "回答"
    assert len(body["sources"]) == 1
    assert body["sources"][0]["document_id"] == str(document.document_id)
    assert body["sources"][0]["title"] == "未削除タイトル"
    assert "削除済み" not in json.dumps(body, ensure_ascii=False)


def test_deleted_document_is_excluded_from_hybrid_keyword_search(
    db_session: Session,
    current_user: User,
) -> None:
    active_doc = Document(
        file_name="active.pdf",
        file_path="/tmp/active.pdf",
        file_size=100,
        file_type="application/pdf",
        hash_value=str(uuid.uuid4()),
        status="completed",
        user_id=current_user.user_id,
    )
    deleted_doc = Document(
        file_name="deleted.pdf",
        file_path="/tmp/deleted.pdf",
        file_size=100,
        file_type="application/pdf",
        hash_value=str(uuid.uuid4()),
        status="completed",
        user_id=current_user.user_id,
        deleted_at=datetime.now(timezone.utc),
    )
    db_session.add_all([active_doc, deleted_doc])
    db_session.flush()
    active_chunk = DocumentChunk(
        document_id=active_doc.document_id,
        chunk_index=0,
        content="検索対象キーワード 未削除チャンク",
    )
    deleted_chunk = DocumentChunk(
        document_id=deleted_doc.document_id,
        chunk_index=0,
        content="検索対象キーワード 削除済みチャンク",
    )
    db_session.add_all([active_chunk, deleted_chunk])
    db_session.commit()

    from app.services.hybrid_search_service import HybridSearchService

    service = HybridSearchService.__new__(HybridSearchService)
    results = service._bm25_search_fallback(
        db=db_session,
        query="検索対象キーワード",
        top_k=10,
    )

    assert [chunk.document_id for chunk, _score in results] == [active_doc.document_id]


def test_deleted_document_is_excluded_from_rag_sources(
    db_session: Session,
    current_user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    active_doc = Document(
        file_name="active.pdf",
        file_path="/tmp/active.pdf",
        file_size=100,
        file_type="application/pdf",
        hash_value=str(uuid.uuid4()),
        status="completed",
        user_id=current_user.user_id,
    )
    deleted_doc = Document(
        file_name="deleted.pdf",
        file_path="/tmp/deleted.pdf",
        file_size=100,
        file_type="application/pdf",
        hash_value=str(uuid.uuid4()),
        status="completed",
        user_id=current_user.user_id,
        deleted_at=datetime.now(timezone.utc),
    )
    db_session.add_all([active_doc, deleted_doc])
    db_session.flush()
    db_session.add_all([
        DocumentChunk(
            document_id=active_doc.document_id,
            chunk_index=0,
            content="RAG除外確認 未削除の根拠",
        ),
        DocumentChunk(
            document_id=deleted_doc.document_id,
            chunk_index=0,
            content="RAG除外確認 削除済みの根拠",
        ),
    ])
    db_session.commit()

    from app.services.hybrid_search_service import HybridSearchService, SearchResult as HybridResult
    from app.services.rag_service import RAGService

    def fake_search(self, db: Session, query: str, top_k: int = 20, vector_threshold: float = 0.0):
        fallback_service = HybridSearchService.__new__(HybridSearchService)
        fallback_results = fallback_service._bm25_search_fallback(
            db=db,
            query=query,
            top_k=top_k,
        )
        return [
            HybridResult(
                chunk_id=chunk.id,
                document_id=chunk.document_id,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                vector_score=0.0,
                bm25_score=score,
                final_score=score,
            )
            for chunk, score in fallback_results
        ]

    async def fake_generate_answer(self, question: str, context: str) -> str:
        return "テスト回答"

    monkeypatch.setattr(HybridSearchService, "search", fake_search)
    monkeypatch.setattr(RAGService, "_rerank", lambda self, question, candidates: candidates)
    monkeypatch.setattr(RAGService, "_generate_answer", fake_generate_answer)

    rag_service = RAGService()
    response = asyncio.run(rag_service.answer(db=db_session, question="RAG除外確認"))

    assert response.answer == "テスト回答"
    assert [source.document_id for source in response.sources] == [str(active_doc.document_id)]
    assert "削除済みの根拠" not in response.context_used


def test_vector_search_queries_join_documents_and_exclude_deleted() -> None:
    from app.repositories.vector_repository import VectorRepository

    captured_sql: list[str] = []

    class FakeResult:
        def all(self):
            return []

    class FakeDb:
        def execute(self, statement):
            captured_sql.append(str(statement))
            return FakeResult()

    fake_db = FakeDb()
    query_embedding = [0.0] * 1024

    VectorRepository.search_similar_chunks(
        db=fake_db,  # type: ignore[arg-type]
        query_embedding=query_embedding,
    )
    VectorRepository.search_similar_documents(
        db=fake_db,  # type: ignore[arg-type]
        query_embedding=query_embedding,
    )

    assert len(captured_sql) == 2
    for sql in captured_sql:
        assert "documents" in sql
        assert "deleted_at IS NULL" in sql


def test_pdf_preview_api_returns_200(
    client: TestClient,
    db_session: Session,
    document: Document,
    tmp_path: Path,
) -> None:
    pdf_path = tmp_path / "preview.pdf"
    pdf_path.write_bytes(b"%PDF-1.4\n% test pdf\n")
    document.file_path = str(pdf_path)
    document.file_type = "application/pdf"
    db_session.commit()

    response = client.get(f"/api/documents/{document.document_id}/preview")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/pdf")


def test_inline_file_api_returns_content_type(
    client: TestClient,
    db_session: Session,
    document: Document,
    tmp_path: Path,
) -> None:
    image_path = tmp_path / "preview.png"
    image_path.write_bytes(b"\x89PNG\r\n\x1a\n")
    document.file_path = str(image_path)
    document.file_type = "image/png"
    db_session.commit()

    response = client.get(f"/api/documents/{document.document_id}/file")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/png")


def test_upload_mime_detection_allows_supported_extensions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cases = [
        ("sample.pdf", "application/pdf", "application/pdf"),
        ("sample.docx", "application/zip", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
        ("sample.pptx", "application/zip", "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
        ("sample.xlsx", "application/zip", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        ("sample.png", "image/png", "image/png"),
        ("sample.jpg", "image/jpeg", "image/jpeg"),
        ("sample.jpeg", "image/jpeg", "image/jpeg"),
        ("sample.txt", "text/plain", "text/plain"),
        ("sample.csv", "text/plain", "text/csv"),
    ]
    for filename, detected, expected in cases:
        monkeypatch.setattr("app.api.routers.documents.magic.from_buffer", lambda *_, **__: detected)
        assert _detect_upload_mime(filename, b"content") == expected


def test_upload_mime_detection_rejects_unsupported_extension() -> None:
    with pytest.raises(HTTPException) as exc:
        _detect_upload_mime("sample.exe", b"content")

    assert exc.value.status_code == 400
