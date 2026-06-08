import { DEPARTMENTS, DOCUMENT_TYPES } from '../../utils/constants';

interface DocumentFiltersProps {
  filters: {
    department: string;
    document_type: string;
    customer: string;
  };
  onChange: (filters: { department: string; document_type: string; customer: string }) => void;
}

export function DocumentFilters({ filters, onChange }: DocumentFiltersProps) {
  return (
    <div className="flex flex-wrap gap-3">
      <select
        value={filters.department}
        onChange={(e) => onChange({ ...filters, department: e.target.value })}
        className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-200 outline-none focus:border-indigo-500"
      >
        <option value="">全部署</option>
        {DEPARTMENTS.filter((d) => d !== 'unknown').map((d) => (
          <option key={d} value={d}>{d}</option>
        ))}
      </select>

      <select
        value={filters.document_type}
        onChange={(e) => onChange({ ...filters, document_type: e.target.value })}
        className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-200 outline-none focus:border-indigo-500"
      >
        <option value="">全文書タイプ</option>
        {DOCUMENT_TYPES.filter((d) => d !== 'unknown').map((d) => (
          <option key={d} value={d}>{d}</option>
        ))}
      </select>

      <input
        type="text"
        value={filters.customer}
        onChange={(e) => onChange({ ...filters, customer: e.target.value })}
        placeholder="顧客名で検索..."
        className="rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-200 placeholder-slate-500 outline-none focus:border-indigo-500"
      />
    </div>
  );
}
