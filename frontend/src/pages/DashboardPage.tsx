import { Link } from 'react-router-dom';
import { PageHeader } from '../components/common/PageHeader';
import { useDocumentsQuery } from '../hooks/useDocuments';
import { Upload, FileText, MessageSquare } from 'lucide-react';

export function DashboardPage() {
  const recentDocs = useDocumentsQuery({ page: 1, limit: 5 });

  return (
    <div>
      <PageHeader title="ダッシュボード" description="AI文書管理システム" />

      {/* Quick actions */}
      <div className="mb-8 grid grid-cols-1 gap-4 md:grid-cols-3">
        <Link
          to="/upload"
          className="flex items-center gap-4 rounded-xl border border-slate-700 bg-slate-900/50 p-5 transition hover:border-indigo-500/30 hover:bg-slate-900"
        >
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-indigo-500/10">
            <Upload className="h-5 w-5 text-indigo-400" />
          </div>
          <div>
            <p className="text-sm font-medium text-slate-200">アップロード</p>
            <p className="text-xs text-slate-500">新しい文書を登録</p>
          </div>
        </Link>

        <Link
          to="/documents"
          className="flex items-center gap-4 rounded-xl border border-slate-700 bg-slate-900/50 p-5 transition hover:border-emerald-500/30 hover:bg-slate-900"
        >
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-emerald-500/10">
            <FileText className="h-5 w-5 text-emerald-400" />
          </div>
          <div>
            <p className="text-sm font-medium text-slate-200">文書一覧</p>
            <p className="text-xs text-slate-500">
              {recentDocs.data ? `${recentDocs.data.total}件の文書` : '読み込み中...'}
            </p>
          </div>
        </Link>

        <Link
          to="/chat"
          className="flex items-center gap-4 rounded-xl border border-slate-700 bg-slate-900/50 p-5 transition hover:border-amber-500/30 hover:bg-slate-900"
        >
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-amber-500/10">
            <MessageSquare className="h-5 w-5 text-amber-400" />
          </div>
          <div>
            <p className="text-sm font-medium text-slate-200">RAGチャット</p>
            <p className="text-xs text-slate-500">文書に質問する</p>
          </div>
        </Link>
      </div>

      {/* Recent documents */}
      <div className="rounded-xl border border-slate-700 bg-slate-900/50 p-5">
        <h2 className="mb-4 text-sm font-semibold text-slate-200">最近の文書</h2>
        {recentDocs.isLoading && (
          <p className="text-sm text-slate-500">読み込み中...</p>
        )}
        {recentDocs.data && recentDocs.data.items.length === 0 && (
          <p className="text-sm text-slate-500">まだ文書がありません</p>
        )}
        {recentDocs.data && recentDocs.data.items.length > 0 && (
          <ul className="divide-y divide-slate-800">
            {recentDocs.data.items.map((item) => (
              <li key={item.id}>
                <Link
                  to={`/documents/${item.id}`}
                  className="flex items-center justify-between py-3 text-sm transition hover:bg-slate-900"
                >
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium text-slate-200">
                      {item.title ?? item.filename}
                    </p>
                    <p className="text-xs text-slate-500">
                      {item.department && `${item.department} · `}
                      {new Date(item.created_at).toLocaleDateString('ja-JP')}
                    </p>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
