import type { DocumentStatus } from '../../types/document';
import { getStatusLabel, getStatusColor } from '../../utils/status';

interface StatusBadgeProps {
  status: DocumentStatus;
}

export function StatusBadge({ status }: StatusBadgeProps) {
  const bgMap: Record<string, string> = {
    pending: 'bg-amber-400/10',
    uploading: 'bg-amber-400/10',
    analyzing: 'bg-amber-400/10',
    processing: 'bg-amber-400/10',
    completed: 'bg-emerald-400/10',
    ready: 'bg-emerald-400/10',
    final: 'bg-blue-400/10',
    error: 'bg-red-400/10',
    failed: 'bg-red-400/10',
  };

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium ${getStatusColor(status)} ${bgMap[status] ?? 'bg-slate-400/10'}`}
    >
      <span
        className={`h-1.5 w-1.5 rounded-full ${
          status === 'processing' || status === 'uploading'
            || status === 'analyzing' || status === 'pending'
            ? 'animate-pulse bg-amber-400'
            : status === 'failed' || status === 'error'
              ? 'bg-red-400'
              : status === 'final'
                ? 'bg-blue-400'
                : 'bg-emerald-400'
        }`}
      />
      {getStatusLabel(status)}
    </span>
  );
}
