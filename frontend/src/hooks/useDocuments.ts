import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  getDocuments,
  getDeletedDocuments,
  getDocument,
  getDocumentStatus,
  uploadDocument,
  commitMetadata,
  deleteDocument,
  restoreDocument,
  purgeDocument,
} from '../api/documents';
import { useUploadStore } from '../stores/uploadStore';
import { isProcessing } from '../utils/status';
import { toUIDocument } from '../utils/transform';
import type { DocumentFilters, MetadataCommitRequest } from '../types/document';
import { POLLING_INTERVAL_MS } from '../utils/constants';

export function useDocumentsQuery(filters: DocumentFilters) {
  return useQuery({
    queryKey: ['documents', filters],
    queryFn: () => getDocuments(filters),
  });
}

export function useDeletedDocumentsQuery(filters: DocumentFilters) {
  return useQuery({
    queryKey: ['deleted-documents', filters],
    queryFn: () => getDeletedDocuments(filters),
  });
}

export function useDocumentQuery(documentId: string | undefined) {
  return useQuery({
    queryKey: ['document', documentId],
    queryFn: () => getDocument(documentId!),
    enabled: !!documentId,
    select: toUIDocument,
  });
}

export function useStatusPolling(documentId: string | null) {
  return useQuery({
    queryKey: ['status', documentId],
    queryFn: () => getDocumentStatus(documentId!),
    enabled: !!documentId,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (status && !isProcessing(status)) return false;
      return POLLING_INTERVAL_MS;
    },
  });
}

export function useUploadMutation() {
  const store = useUploadStore.getState();

  return useMutation({
    mutationFn: uploadDocument,
    onMutate: () => {
      store.setUploading();
    },
    onSuccess: (data) => {
      store.setProcessing(data.document_id, data.job_id);
    },
    onError: (error) => {
      const message = error instanceof Error ? error.message : 'アップロードに失敗しました';
      store.setError(message);
    },
  });
}

export function useCommitMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ documentId, request }: { documentId: string; request: MetadataCommitRequest }) =>
      commitMetadata(documentId, request),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ['documents'] });
      queryClient.invalidateQueries({ queryKey: ['document', variables.documentId] });
    },
  });
}

export function useDeleteDocumentMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: deleteDocument,
    onSuccess: (_data, documentId) => {
      queryClient.invalidateQueries({ queryKey: ['documents'] });
      queryClient.invalidateQueries({ queryKey: ['document', documentId] });
    },
  });
}

export function useRestoreDocumentMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: restoreDocument,
    onSuccess: (_data, documentId) => {
      queryClient.invalidateQueries({ queryKey: ['documents'] });
      queryClient.invalidateQueries({ queryKey: ['deleted-documents'] });
      queryClient.invalidateQueries({ queryKey: ['document', documentId] });
    },
  });
}

export function usePurgeDocumentMutation() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: purgeDocument,
    onSuccess: (_data, documentId) => {
      queryClient.invalidateQueries({ queryKey: ['documents'] });
      queryClient.invalidateQueries({ queryKey: ['deleted-documents'] });
      queryClient.invalidateQueries({ queryKey: ['document', documentId] });
    },
  });
}
