import type { UIDocument, Entity } from '../../types/document';
import { DEPARTMENTS, DOCUMENT_TYPES } from '../../utils/constants';
import { useState } from 'react';

interface MetadataEditorProps {
  document: UIDocument;
  onCommit: (editedData: {
    selected_title: string;
    summary: string;
    department: string | null;
    document_type: string | null;
    keywords: string[];
    project_names: string[];
    customer_names: string[];
    entities: Entity[];
    products_or_equipments: string[];
    suggested_filename: string | null;
  }) => void;
  isCommitting: boolean;
}

const toCsv = (items: string[]) => items.join(', ');
const fromCsv = (value: string) => value
  .split(',')
  .map(item => item.trim())
  .filter(Boolean);

export function MetadataEditor({ document: doc, onCommit, isCommitting }: MetadataEditorProps) {
  const [selectedTitle, setSelectedTitle] = useState(doc.title ?? '');
  const [summary, setSummary] = useState(doc.summary ?? '');
  const [department, setDepartment] = useState(doc.department ?? '');
  const [documentType, setDocumentType] = useState(doc.documentType ?? '');
  const [suggestedFilename, setSuggestedFilename] = useState(doc.suggestedFilename ?? '');
  const [keywords, setKeywords] = useState(toCsv(doc.keywords));
  const [projectNames, setProjectNames] = useState(toCsv(doc.projectNames));
  const [customerNames, setCustomerNames] = useState(toCsv(doc.customerNames));
  const [productsOrEquipments, setProductsOrEquipments] = useState(toCsv(doc.productsOrEquipments));

  const handleCommit = () => {
    onCommit({
      selected_title: selectedTitle,
      summary,
      department: department || null,
      document_type: documentType || null,
      keywords: fromCsv(keywords),
      project_names: fromCsv(projectNames),
      customer_names: fromCsv(customerNames),
      entities: doc.entities,
      products_or_equipments: fromCsv(productsOrEquipments),
      suggested_filename: suggestedFilename || null,
    });
  };

  return (
    <div className="space-y-5 rounded-xl border border-slate-700 bg-slate-900/80 p-6">
      <h3 className="text-sm font-semibold text-slate-200">メタデータ編集</h3>

      {/* Title */}
      <div>
        <label className="mb-1.5 block text-xs font-medium text-slate-400">タイトル</label>
        {doc.titleCandidates.length > 0 && (
          <div className="mb-2 flex flex-wrap gap-1.5">
            {doc.titleCandidates.map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => setSelectedTitle(c)}
                className={`rounded-lg px-3 py-1 text-xs transition ${
                  selectedTitle === c
                    ? 'bg-indigo-500/20 text-indigo-300 ring-1 ring-indigo-500/30'
                    : 'bg-slate-800 text-slate-400 hover:bg-slate-700'
                }`}
              >
                {c}
              </button>
            ))}
          </div>
        )}
        <input
          type="text"
          value={selectedTitle}
          onChange={(e) => setSelectedTitle(e.target.value)}
          className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-200 outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/30"
        />
      </div>

      <div>
        <label className="mb-1.5 block text-xs font-medium text-slate-400">推奨ファイル名</label>
        <input
          type="text"
          value={suggestedFilename}
          onChange={(e) => setSuggestedFilename(e.target.value)}
          className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-200 outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/30"
        />
      </div>

      {/* Summary */}
      <div>
        <label className="mb-1.5 block text-xs font-medium text-slate-400">要約</label>
        <textarea
          value={summary}
          onChange={(e) => setSummary(e.target.value)}
          rows={4}
          className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-200 outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/30"
        />
      </div>

      <div>
        <label className="mb-1.5 block text-xs font-medium text-slate-400">キーワード</label>
        <input
          type="text"
          value={keywords}
          onChange={(e) => setKeywords(e.target.value)}
          className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-200 outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/30"
        />
      </div>

      <div>
        <label className="mb-1.5 block text-xs font-medium text-slate-400">製品・設備名</label>
        <input
          type="text"
          value={productsOrEquipments}
          onChange={(e) => setProductsOrEquipments(e.target.value)}
          className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-200 outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/30"
        />
      </div>

      {/* Department & Document Type */}
      <div className="grid grid-cols-2 gap-4">
        <div>
          <label className="mb-1.5 block text-xs font-medium text-slate-400">部署</label>
          <select
            value={department}
            onChange={(e) => setDepartment(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-200 outline-none focus:border-indigo-500"
          >
            <option value="">選択してください</option>
            {DEPARTMENTS.map((d) => (
              <option key={d} value={d}>{d}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="mb-1.5 block text-xs font-medium text-slate-400">文書タイプ</label>
          <select
            value={documentType}
            onChange={(e) => setDocumentType(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-200 outline-none focus:border-indigo-500"
          >
            <option value="">選択してください</option>
            {DOCUMENT_TYPES.map((d) => (
              <option key={d} value={d}>{d}</option>
            ))}
          </select>
        </div>
      </div>

      {/* Entities */}
      {doc.entities.length > 0 && (
        <div>
          <label className="mb-1.5 block text-xs font-medium text-slate-400">エンティティ</label>
          <div className="flex flex-wrap gap-1.5">
            {doc.entities.map((e, i) => (
              <span
                key={`${e.name}-${i}`}
                className="rounded-full bg-slate-800 px-3 py-1 text-xs text-slate-300"
              >
                {e.name}
                <span className="ml-1 text-slate-500">({e.entity_type})</span>
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Customer / Project names */}
      {doc.customerNames.length > 0 && (
        <div>
          <label className="mb-1.5 block text-xs font-medium text-slate-400">顧客名</label>
          <input
            type="text"
            value={customerNames}
            onChange={(e) => setCustomerNames(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-200 outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/30"
          />
        </div>
      )}

      {doc.projectNames.length > 0 && (
        <div>
          <label className="mb-1.5 block text-xs font-medium text-slate-400">プロジェクト名</label>
          <input
            type="text"
            value={projectNames}
            onChange={(e) => setProjectNames(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-200 outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/30"
          />
        </div>
      )}

      {/* Commit button */}
      <button
        type="button"
        onClick={handleCommit}
        disabled={isCommitting || !selectedTitle}
        className="w-full rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {isCommitting ? '保存中...' : '承認して保存'}
      </button>
    </div>
  );
}
