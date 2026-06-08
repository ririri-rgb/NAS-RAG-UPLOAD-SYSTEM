import { useNavigate } from 'react-router-dom';
import type { DocumentListItem } from '../../types/document';
import { StatusBadge } from '../common/StatusBadge';
import { ExternalLink, Trash2 } from 'lucide-react';

interface DocumentTableProps {
  items: DocumentListItem[];
  onDelete?: (item: DocumentListItem) => void;
  deletingId?: string | null;
}

export function DocumentTable({ items, onDelete, deletingId }: DocumentTableProps) {
  const navigate = useNavigate();
  const openDetail = (id: string) => navigate(`/documents/${id}`);

  if (items.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center rounded-xl border border-slate-700 bg-slate-900/50 py-16">
        <p className="text-sm text-slate-500">文書が見つかりませんでした</p>
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-xl border border-slate-700 bg-slate-950">
      <table className="w-full table-fixed">
        <thead>
          <tr className="border-b border-slate-700 bg-slate-900">
            <th className="w-[44%] px-4 py-3 text-left text-xs font-medium text-slate-400">
              文書
            </th>
            <th className="w-[18%] px-4 py-3 text-left text-xs font-medium text-slate-400">
              分類
            </th>
            <th className="w-[18%] px-4 py-3 text-left text-xs font-medium text-slate-400">
              関連情報
            </th>
            <th className="w-[10%] px-4 py-3 text-left text-xs font-medium text-slate-400">
              状態
            </th>
            <th className="w-[10%] px-4 py-3 text-right text-xs font-medium text-slate-400">
              操作
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-800">
          {items.map((item) => (
            <tr
              key={item.id}
              onClick={() => openDetail(item.id)}
              className="cursor-pointer transition hover:bg-slate-900"
            >
              <td className="px-4 py-4 align-top">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-slate-100">
                    {item.title ?? item.filename}
                  </p>
                  <p className="mt-1 truncate text-xs text-slate-500">
                    {item.filename}
                  </p>
                  {item.summary && (
                    <p className="mt-2 overflow-hidden text-sm leading-5 text-slate-400 [display:-webkit-box] [-webkit-box-orient:vertical] [-webkit-line-clamp:2]">
                      {item.summary}
                    </p>
                  )}
                  {item.suggested_filename && (
                    <p className="mt-2 truncate text-xs text-indigo-300">
                      推奨: {item.suggested_filename}
                    </p>
                  )}
                </div>
              </td>
              <td className="px-4 py-4 align-top text-sm text-slate-400">
                <div className="space-y-1.5">
                  <p>{item.department ?? '—'}</p>
                  <p>{item.document_type ?? '—'}</p>
                  <p className="text-xs text-slate-500">
                    更新: {item.updated_at ? new Date(item.updated_at).toLocaleDateString('ja-JP') : '—'}
                  </p>
                </div>
              </td>
              <td className="px-4 py-4 align-top">
                <div className="space-y-2">
                  {item.customer_names.length > 0 && (
                    <div className="flex flex-wrap gap-1">
                      {item.customer_names.slice(0, 2).map((name) => (
                        <span key={name} className="rounded-full bg-emerald-500/10 px-2 py-0.5 text-xs text-emerald-300">
                          {name}
                        </span>
                      ))}
                    </div>
                  )}
                  {item.project_names.length > 0 && (
                    <div className="flex flex-wrap gap-1">
                      {item.project_names.slice(0, 2).map((name) => (
                        <span key={name} className="rounded-full bg-amber-500/10 px-2 py-0.5 text-xs text-amber-300">
                          {name}
                        </span>
                      ))}
                    </div>
                  )}
                  {item.keywords.length > 0 && (
                    <div className="flex flex-wrap gap-1">
                      {item.keywords.slice(0, 6).map((keyword) => (
                        <span key={keyword} className="rounded-full bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
                          {keyword}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </td>
              <td className="px-4 py-4 align-top">
                <StatusBadge status={item.status} />
                <p className="mt-2 text-xs text-slate-500">
                  {new Date(item.created_at).toLocaleDateString('ja-JP')}
                </p>
              </td>
              <td className="px-4 py-4 text-right align-top">
                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={(event) => {
                      event.stopPropagation();
                      openDetail(item.id);
                    }}
                    className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-slate-800 text-slate-300 transition hover:bg-slate-700"
                    aria-label={`${item.title ?? item.filename}の詳細`}
                  >
                    <ExternalLink className="h-4 w-4" />
                  </button>
                  {onDelete && (
                    <button
                      type="button"
                      onClick={(event) => {
                        event.stopPropagation();
                        onDelete(item);
                      }}
                      disabled={deletingId === item.id}
                      className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-rose-500/10 text-rose-300 transition hover:bg-rose-500/20 disabled:cursor-not-allowed disabled:opacity-50"
                      aria-label={`${item.title ?? item.filename}を削除`}
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  )}
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
