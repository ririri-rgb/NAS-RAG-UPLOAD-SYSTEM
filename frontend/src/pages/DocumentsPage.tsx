import { useState } from 'react';
import toast from 'react-hot-toast';
import { PageHeader } from '../components/common/PageHeader';
import { DocumentTable } from '../components/documents/DocumentTable';
import { DocumentFilters } from '../components/documents/DocumentFilters';
import { LoadingSpinner } from '../components/common/LoadingSpinner';
import { ErrorMessage } from '../components/common/ErrorMessage';
import { useDeleteDocumentMutation, useDocumentsQuery } from '../hooks/useDocuments';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import type { DocumentListItem } from '../types/document';

export function DocumentsPage() {
  const [page, setPage] = useState(1);
  const [filters, setFilters] = useState({
    department: '',
    document_type: '',
    customer: '',
  });
  const deleteMutation = useDeleteDocumentMutation();

  const handleDelete = async (item: DocumentListItem) => {
    const confirmed = window.confirm(
      'この文書を削除しますか？この操作後、一覧と検索対象から非表示になります。'
    );
    if (!confirmed) return;

    try {
      await deleteMutation.mutateAsync(item.id);
      toast.success('文書を削除しました');
    } catch {
      toast.error('文書の削除に失敗しました');
    }
  };

  const limit = 20;
  const query = useDocumentsQuery({
    page,
    limit,
    department: filters.department || undefined,
    document_type: filters.document_type || undefined,
    customer: filters.customer || undefined,
  });

  const totalPages = query.data ? Math.ceil(query.data.total / limit) : 0;

  return (
    <div>
      <PageHeader
        title="文書一覧"
        description={query.data ? `全${query.data.total}件` : undefined}
      />

      <div className="mb-4">
        <DocumentFilters
          filters={filters}
          onChange={(f) => {
            setFilters(f);
            setPage(1);
          }}
        />
      </div>

      {query.isLoading && (
        <div className="flex justify-center py-16">
          <LoadingSpinner size="lg" />
        </div>
      )}

      {query.isError && (
        <ErrorMessage message="文書一覧の取得に失敗しました" onRetry={() => query.refetch()} />
      )}

      {query.data && (
        <>
          <DocumentTable
            items={query.data.items}
            onDelete={handleDelete}
            deletingId={deleteMutation.variables ?? null}
          />

          {totalPages > 1 && (
            <div className="mt-4 flex items-center justify-center gap-3">
              <button
                type="button"
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                disabled={page <= 1}
                className="flex items-center gap-1 rounded-lg bg-slate-800 px-3 py-1.5 text-sm text-slate-300 transition hover:bg-slate-700 disabled:opacity-40"
              >
                <ChevronLeft className="h-4 w-4" />
                前へ
              </button>
              <span className="text-sm text-slate-400">
                {page} / {totalPages}
              </span>
              <button
                type="button"
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                disabled={page >= totalPages}
                className="flex items-center gap-1 rounded-lg bg-slate-800 px-3 py-1.5 text-sm text-slate-300 transition hover:bg-slate-700 disabled:opacity-40"
              >
                次へ
                <ChevronRight className="h-4 w-4" />
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
