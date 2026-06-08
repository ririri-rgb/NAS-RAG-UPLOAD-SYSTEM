import { FileText } from 'lucide-react';
import type { RAGSource } from '../../types/rag';

interface SourceListProps {
  sources: RAGSource[];
}

export function SourceList({ sources }: SourceListProps) {
  if (sources.length === 0) return null;

  return (
    <div className="space-y-2">
      <p className="text-xs font-medium text-slate-400">参考ソース ({sources.length}件)</p>
      <div className="space-y-1.5">
        {sources.map((source, index) => (
          <div
            key={source.chunk_id}
            className="rounded-lg border border-slate-700 bg-slate-900/50 p-3"
          >
            <div className="mb-1 flex items-center gap-2">
              <FileText className="h-3.5 w-3.5 text-indigo-400" />
              <span className="text-xs font-medium text-indigo-300">
                {source.title ? `${source.title} / ソース ${index + 1}` : `ソース ${index + 1}`}
              </span>
              {source.score != null && (
                <span className="text-xs text-slate-500">
                  (スコア: {source.score.toFixed(3)})
                </span>
              )}
            </div>
            <p className="line-clamp-3 text-xs leading-relaxed text-slate-400">
              {source.content}
            </p>
          </div>
        ))}
      </div>
    </div>
  );
}
