import type { RAGQueryRequest, RAGQueryResponse } from '../types/rag';
import apiClient from './axios';

export async function queryRAG(request: RAGQueryRequest): Promise<RAGQueryResponse> {
  const { data } = await apiClient.post<RAGQueryResponse>('/rag/query', request);
  return data;
}
