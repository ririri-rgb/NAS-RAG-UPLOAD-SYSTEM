import { useMutation } from '@tanstack/react-query';
import { queryRAG } from '../api/rag';
import type { RAGQueryRequest } from '../types/rag';

export function useRAGMutation() {
  return useMutation({
    mutationFn: (request: RAGQueryRequest) => queryRAG(request),
  });
}
