import { useState } from 'react';
import axios from 'axios';
import toast from 'react-hot-toast';
import { RotateCcw, Trash2 } from 'lucide-react';
import { PageHeader } from '../components/common/PageHeader';
import { LoadingSpinner } from '../components/common/LoadingSpinner';
import { ErrorMessage } from '../components/common/ErrorMessage';
import { StatusBadge } from '../components/common/StatusBadge';
import {
  useDeletedDocumentsQuery,
  usePurgeDocumentMutation,
  useRestoreDocumentMutation,
} from '../hooks/useDocuments';
import { useAuthStore } from '../stores/authStore';
import type { DeletedDocumentListItem } from '../types/document';

function getErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === 'string') return detail;
  }
  return '文書の復元に失敗しました';
}

export function DeletedDocumentsPage() {
  const [page] = useState(1);
  const limit = 50;
  const query = useDeletedDocumentsQuery({ page, limit });
  const restoreMutation = useRestoreDocumentMutation();
  const purgeMutation = usePurgeDocumentMutation();
  const user = useAuthStore((state) => state.user);
  const isAdmin = user?.role === 'admin';

  const handleRestore = async (item: DeletedDocumentListItem) => {
    const confirmed = window.confirm('この文書を復元しますか？通常の文書一覧と検索対象に戻ります。');
    if (!confirmed) return;

    try {
      await restoreMutation.mutateAsync(item.id);
      toast.success('文書を復元しました');
    } catch (error) {
      toast.error(getErrorMessage(error));
    }
  };

  const handlePurge = async (item: DeletedDocumentListItem) => {
    const firstConfirmed = window.confirm(
      'この文書を完全削除します。DB、タグ、チャンク、アップロードファイルが削除され、復元できません。本当に実行しますか？'
    );
    if (!firstConfirmed) return;

    const secondConfirmed = window.confirm(
      `最終確認です。「${item.title ?? item.filename}」を完全削除します。この操作は取り消せません。`
    );
    if (!secondConfirmed) return;

    try {
      await purgeMutation.mutateAsync(item.id);
      toast.success('文書を完全削除しました');
    } catch (error) {
      toast.error(getErrorMessage(error) || '文書の完全削除に失敗しました');
    }
  };

  return (
    <div>
      <PageHeader
        title="削除済み文書"
        description={query.data ? `全${query.data.total}件` : '管理者向け'}
      />

      {query.isLoading && (
        <div className="flex justify-center py-16">
          <LoadingSpinner size="lg" />
        </div>
      )}

      {query.isError && (
        <ErrorMessage message="削除済み文書一覧の取得に失敗しました" onRetry={() => query.refetch()} />
      )}

      {query.data && query.data.items.length === 0 && (
        <div className="flex flex-col items-center justify-center rounded-xl border border-slate-700 bg-slate-900/50 py-16">
          <p className="text-sm text-slate-500">削除済み文書はありません</p>
        </div>
      )}

      {query.data && query.data.items.length > 0 && (
        <div className="overflow-hidden rounded-xl border border-slate-700 bg-slate-950">
          <table className="w-full table-fixed">
            <thead>
              <tr className="border-b border-slate-700 bg-slate-900">
                <th className="w-[36%] px-4 py-3 text-left text-xs font-medium text-slate-400">
                  文書
                </th>
                <th className="w-[16%] px-4 py-3 text-left text-xs font-medium text-slate-400">
                  分類
                </th>
                <th className="w-[16%] px-4 py-3 text-left text-xs font-medium text-slate-400">
                  削除日時
                </th>
                <th className="w-[12%] px-4 py-3 text-left text-xs font-medium text-slate-400">
                  状態
                </th>
                <th className="w-[20%] px-4 py-3 text-right text-xs font-medium text-slate-400">
                  操作
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {query.data.items.map((item) => (
                <tr key={item.id} className="transition hover:bg-slate-900">
                  <td className="px-4 py-4 align-top">
                    <p className="truncate text-sm font-medium text-slate-100">
                      {item.title ?? item.filename}
                    </p>
                    <p className="mt-1 truncate text-xs text-slate-500">{item.filename}</p>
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
                  </td>
                  <td className="px-4 py-4 align-top text-sm text-slate-400">
                    <div className="space-y-1.5">
                      <p>{item.department ?? '—'}</p>
                      <p>{item.document_type ?? '—'}</p>
                    </div>
                  </td>
                  <td className="px-4 py-4 align-top text-sm text-slate-400">
                    {new Date(item.deleted_at).toLocaleString('ja-JP')}
                  </td>
                  <td className="px-4 py-4 align-top">
                    <StatusBadge status={item.status} />
                  </td>
                  <td className="px-4 py-4 text-right align-top">
                    <div className="flex flex-wrap justify-end gap-2">
                      <button
                        type="button"
                        onClick={() => handleRestore(item)}
                        disabled={restoreMutation.variables === item.id}
                        className="inline-flex items-center gap-2 rounded-lg bg-emerald-500/10 px-3 py-2 text-sm font-medium text-emerald-300 transition hover:bg-emerald-500/20 disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        <RotateCcw className="h-4 w-4" />
                        復元
                      </button>
                      {isAdmin && (
                        <button
                          type="button"
                          onClick={() => handlePurge(item)}
                          disabled={purgeMutation.variables === item.id}
                          className="inline-flex items-center gap-2 rounded-lg bg-rose-500/10 px-3 py-2 text-sm font-medium text-rose-300 transition hover:bg-rose-500/20 disabled:cursor-not-allowed disabled:opacity-50"
                        >
                          <Trash2 className="h-4 w-4" />
                          完全削除
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
