import apiClient from './axios';
import type {
  BackendDocument,
  DocumentStatusResponse,
  UploadResponse,
  DocumentListResponse,
  DeletedDocumentListResponse,
  DocumentFilters,
  MetadataCommitRequest,
  MetadataCommitResponse,
  RestoreDocumentResponse,
} from '../types/document';
import { sanitizeSummary } from '../utils/transform';

export async function uploadDocument(file: File): Promise<UploadResponse> {
  const formData = new FormData();
  formData.append('file', file);

  const { data } = await apiClient.post<any>('/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
  const documentId = data.upload_id;
  await apiClient.post(`/analyze/${documentId}`);
  
  return {
    document_id: documentId,
    job_id: documentId, // backend doesn't provide job_id
    status: 'processing'
  };
}

export async function getDocumentStatus(documentId: string): Promise<DocumentStatusResponse> {
  const { data } = await apiClient.get<any>(`/status/${documentId}`);
  return {
    document_id: documentId,
    status: data.status,
    progress: data.progress || (data.status === 'completed' ? 100 : 0)
  };
}

export async function getDocument(documentId: string): Promise<BackendDocument> {
  const { data } = await apiClient.get<BackendDocument>(`/documents/${documentId}`);
  return data;
}

export async function getDocumentPreviewBlob(documentId: string): Promise<Blob> {
  const { data } = await apiClient.get<Blob>(`/documents/${documentId}/file`, {
    responseType: 'blob',
  });
  return data;
}

export async function getDocumentTextPreview(documentId: string): Promise<string> {
  const { data } = await apiClient.get<{ text: string }>(`/documents/${documentId}/preview/text`);
  return data.text;
}

export async function getDocuments(filters: DocumentFilters): Promise<DocumentListResponse> {
  const params = {
    page: filters.page,
    limit: filters.limit,
    department: filters.department,
    document_type: filters.document_type,
    customer: filters.customer,
    status: filters.status,
  };
  const { data } = await apiClient.get<any[]>('/documents', { params });
  
  const items = data.map(doc => ({
    id: doc.document_id,
    filename: doc.file_name,
    status: doc.status,
    title: doc.title ?? null,
    summary: sanitizeSummary(doc.summary),
    department: doc.department ?? null,
    document_type: doc.document_type ?? null,
    suggested_filename: doc.suggested_filename ?? null,
    keywords: doc.keywords ?? [],
    customer_names: doc.customer_names ?? [],
    project_names: doc.project_names ?? [],
    created_at: doc.created_at || new Date().toISOString(),
    updated_at: doc.updated_at ?? null,
  }));

  return { items, total: items.length };
}

export async function getDeletedDocuments(filters: DocumentFilters): Promise<DeletedDocumentListResponse> {
  const params = {
    page: filters.page,
    limit: filters.limit,
  };
  const { data } = await apiClient.get<any[]>('/admin/documents/deleted', { params });

  const items = data.map(doc => ({
    id: doc.document_id,
    filename: doc.file_name,
    status: doc.status,
    title: doc.title ?? null,
    summary: sanitizeSummary(doc.summary),
    department: doc.department ?? null,
    document_type: doc.document_type ?? null,
    suggested_filename: doc.suggested_filename ?? null,
    keywords: doc.keywords ?? [],
    customer_names: doc.customer_names ?? [],
    project_names: doc.project_names ?? [],
    created_at: doc.created_at || new Date().toISOString(),
    updated_at: doc.updated_at ?? null,
    deleted_at: doc.deleted_at,
    deleted_by: doc.deleted_by ?? null,
  }));

  return { items, total: items.length };
}

export async function commitMetadata(
  documentId: string,
  request: MetadataCommitRequest
): Promise<MetadataCommitResponse> {
  const { data } = await apiClient.put<MetadataCommitResponse>(
    `/documents/${documentId}/metadata/commit`,
    request
  );
  return data;
}

export async function deleteDocument(documentId: string): Promise<void> {
  await apiClient.delete(`/documents/${documentId}`);
}

export async function restoreDocument(documentId: string): Promise<RestoreDocumentResponse> {
  const { data } = await apiClient.post<RestoreDocumentResponse>(
    `/admin/documents/${documentId}/restore`
  );
  return data;
}

export async function purgeDocument(documentId: string): Promise<void> {
  await apiClient.delete(`/admin/documents/${documentId}/purge`);
}
