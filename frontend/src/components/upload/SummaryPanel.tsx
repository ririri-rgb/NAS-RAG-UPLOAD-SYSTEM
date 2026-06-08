import { FileText } from 'lucide-react';
import { sanitizeSummary } from '../../utils/transform';

interface SummaryPanelProps {
  summary: string | null;
  label?: string;
}

export function SummaryPanel({ summary, label = '要約 (Summary)' }: SummaryPanelProps) {
  const displaySummary = sanitizeSummary(summary);
  if (!displaySummary) return null;

  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900/80 p-5">
      <div className="mb-3 flex items-center gap-2">
        <FileText className="h-4 w-4 text-indigo-400" />
        <h3 className="text-sm font-semibold text-slate-200">{label}</h3>
      </div>
      <p className="text-sm leading-relaxed text-slate-300">{displaySummary}</p>
    </div>
  );
}
