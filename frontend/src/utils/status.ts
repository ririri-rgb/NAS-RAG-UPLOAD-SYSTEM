import type { DocumentStatus } from '../types/document';

// Backend uses 'completed', contract uses 'ready' — treat both as ready
export function isReady(status: string): boolean {
  return status === 'ready' || status === 'completed';
}

export function isProcessing(status: string): boolean {
  return status === 'processing' || status === 'uploading' || status === 'analyzing' || status === 'pending';
}

export function isFailed(status: string): boolean {
  return status === 'failed' || status === 'error';
}

export function isFinal(status: DocumentStatus): boolean {
  return status === 'final';
}

export function getStatusLabel(status: DocumentStatus): string {
  switch (status) {
    case 'uploading': return 'アップロード中';
    case 'pending': return '待機中';
    case 'analyzing': return '解析準備中';
    case 'processing': return '解析中';
    case 'completed':
    case 'ready': return '編集可能';
    case 'final': return '確定済み';
    case 'error':
    case 'failed': return 'エラー';
    default: return '不明';
  }
}

export function getStatusColor(status: DocumentStatus): string {
  switch (status) {
    case 'uploading':
    case 'pending':
    case 'analyzing':
    case 'processing': return 'text-amber-400';
    case 'completed':
    case 'ready': return 'text-emerald-400';
    case 'final': return 'text-blue-400';
    case 'error':
    case 'failed': return 'text-red-400';
    default: return 'text-slate-400';
  }
}
