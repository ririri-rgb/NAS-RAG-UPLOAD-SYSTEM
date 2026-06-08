import { useNavigate, useParams } from 'react-router-dom';
import toast from 'react-hot-toast';
import { useDeleteDocumentMutation, useDocumentQuery } from '../hooks/useDocuments';
import { PageHeader } from '../components/common/PageHeader';
import { SummaryPanel } from '../components/upload/SummaryPanel';
import { StatusBadge } from '../components/common/StatusBadge';
import { LoadingSpinner } from '../components/common/LoadingSpinner';
import { ErrorMessage } from '../components/common/ErrorMessage';
import { PDFPreview } from '../components/documents/PDFPreview';
import { FileText, Building2, Tag, Users, FolderOpen, Trash2 } from 'lucide-react';

export function DocumentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { data: doc, isLoading, isError, refetch } = useDocumentQuery(id);
  const deleteMutation = useDeleteDocumentMutation();

  if (isLoading) {
    return (
      <div className="flex justify-center py-16">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  if (isError || !doc) {
    return <ErrorMessage message="文書の取得に失敗しました" onRetry={refetch} />;
  }
  const summaryLabel = doc.mimeType?.startsWith('image/') ? '内容説明' : undefined;

  const handleDelete = async () => {
    const confirmed = window.confirm(
      'この文書を削除しますか？この操作後、一覧と検索対象から非表示になります。'
    );
    if (!confirmed) return;

    try {
      await deleteMutation.mutateAsync(doc.id);
      toast.success('文書を削除しました');
      navigate('/documents');
    } catch {
      toast.error('文書の削除に失敗しました');
    }
  };

  return (
    <div>
      <PageHeader
        title={doc.title ?? doc.filename}
        description={doc.originalFilename}
        action={(
          <div className="flex items-center gap-3">
            <StatusBadge status={doc.status} />
            <button
              type="button"
              onClick={handleDelete}
              disabled={deleteMutation.isPending}
              className="inline-flex items-center gap-2 rounded-lg bg-rose-500/10 px-3 py-2 text-sm font-medium text-rose-300 transition hover:bg-rose-500/20 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Trash2 className="h-4 w-4" />
              削除
            </button>
          </div>
        )}
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <PDFPreview
          documentId={doc.id}
          filename={doc.filename}
          fileSize={doc.fileSize}
          mimeType={doc.mimeType}
        />

        {/* Right: Summary + Metadata */}
        <div className="space-y-5">
          {/* Summary at top */}
          <SummaryPanel summary={doc.summary} label={summaryLabel} />

          {/* Metadata cards */}
          <div className="rounded-xl border border-slate-700 bg-slate-900/80 p-5">
            <h3 className="mb-4 text-sm font-semibold text-slate-200">メタデータ</h3>
            <dl className="space-y-3">
              {doc.department && (
                <div className="flex items-start gap-3">
                  <Building2 className="mt-0.5 h-4 w-4 text-slate-500" />
                  <div>
                    <dt className="text-xs text-slate-500">部署</dt>
                    <dd className="text-sm text-slate-200">{doc.department}</dd>
                  </div>
                </div>
              )}
              {doc.documentType && (
                <div className="flex items-start gap-3">
                  <Tag className="mt-0.5 h-4 w-4 text-slate-500" />
                  <div>
                    <dt className="text-xs text-slate-500">文書タイプ</dt>
                    <dd className="text-sm text-slate-200">{doc.documentType}</dd>
                  </div>
                </div>
              )}
              {doc.suggestedFilename && (
                <div className="flex items-start gap-3">
                  <FileText className="mt-0.5 h-4 w-4 text-slate-500" />
                  <div>
                    <dt className="text-xs text-slate-500">推奨ファイル名</dt>
                    <dd className="text-sm text-slate-200">{doc.suggestedFilename}</dd>
                  </div>
                </div>
              )}
            </dl>
          </div>

          {doc.keywords.length > 0 && (
            <div className="rounded-xl border border-slate-700 bg-slate-900/80 p-5">
              <h3 className="mb-3 text-sm font-semibold text-slate-200">キーワード</h3>
              <div className="flex flex-wrap gap-1.5">
                {doc.keywords.map((keyword) => (
                  <span
                    key={keyword}
                    className="rounded-full bg-slate-800 px-3 py-1 text-xs text-slate-300"
                  >
                    {keyword}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Entities */}
          {doc.entities.length > 0 && (
            <div className="rounded-xl border border-slate-700 bg-slate-900/80 p-5">
              <h3 className="mb-3 text-sm font-semibold text-slate-200">エンティティ</h3>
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

          {doc.productsOrEquipments.length > 0 && (
            <div className="rounded-xl border border-slate-700 bg-slate-900/80 p-5">
              <h3 className="mb-3 text-sm font-semibold text-slate-200">製品・設備</h3>
              <div className="flex flex-wrap gap-1.5">
                {doc.productsOrEquipments.map((name) => (
                  <span key={name} className="rounded-full bg-cyan-500/10 px-3 py-1 text-xs text-cyan-300">
                    {name}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Customer / Project */}
          {(doc.customerNames.length > 0 || doc.projectNames.length > 0) && (
            <div className="rounded-xl border border-slate-700 bg-slate-900/80 p-5">
              {doc.customerNames.length > 0 && (
                <div className="mb-3">
                  <div className="mb-2 flex items-center gap-2">
                    <Users className="h-4 w-4 text-slate-500" />
                    <span className="text-xs font-medium text-slate-400">顧客名</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {doc.customerNames.map((name) => (
                      <span key={name} className="rounded-full bg-emerald-500/10 px-3 py-1 text-xs text-emerald-300">
                        {name}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              {doc.projectNames.length > 0 && (
                <div>
                  <div className="mb-2 flex items-center gap-2">
                    <FolderOpen className="h-4 w-4 text-slate-500" />
                    <span className="text-xs font-medium text-slate-400">プロジェクト</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {doc.projectNames.map((name) => (
                      <span key={name} className="rounded-full bg-amber-500/10 px-3 py-1 text-xs text-amber-300">
                        {name}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
