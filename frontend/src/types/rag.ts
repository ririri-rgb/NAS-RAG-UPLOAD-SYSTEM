export interface RAGQueryRequest {
  question: string;
  top_k?: number;
}

export interface RAGSource {
  chunk_id: string;
  content: string;
  document_id: string;
  title?: string | null;
  score?: number;
}

export interface RAGQueryResponse {
  answer: string;
  sources: RAGSource[];
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  sources?: RAGSource[];
  timestamp: Date;
  isLoading?: boolean;
  isError?: boolean;
}
