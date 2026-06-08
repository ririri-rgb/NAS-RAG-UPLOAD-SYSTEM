import { File as FileIcon, Loader2, CheckCircle, XCircle } from 'lucide-react';

interface UploadProgressProps {
  filename: string;
  status: string;
  progress: number;
}

export function UploadProgress({ filename, status, progress }: UploadProgressProps) {
  const isUploading = status === 'uploading';
  const isProcessing = status === 'processing' || status === 'analyzing' || status === 'pending';
  const isFailed = status === 'failed' || status === 'error';
  const isDone = status === 'completed' || status === 'ready';

  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900/80 p-5">
      <div className="flex items-center gap-3">
        <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-slate-800">
          <FileIcon className="h-5 w-5 text-slate-400" />
        </div>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium text-slate-200">{filename}</p>
          <p className="mt-0.5 text-xs text-slate-500">
            {isUploading && 'アップロード中...'}
            {status === 'pending' && '解析を開始しています...'}
            {status === 'analyzing' && '解析ジョブを準備しています...'}
            {status === 'processing' && 'AIが文書を解析しています...'}
            {isDone && '解析完了'}
            {isFailed && 'エラーが発生しました'}
          </p>
        </div>
        <div>
          {(isUploading || isProcessing) && (
            <Loader2 className="h-5 w-5 animate-spin text-indigo-400" />
          )}
          {isDone && <CheckCircle className="h-5 w-5 text-emerald-400" />}
          {isFailed && <XCircle className="h-5 w-5 text-red-400" />}
        </div>
      </div>

      {(isUploading || isProcessing) && (
        <div className="mt-3">
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
            <div
              className="h-full rounded-full bg-indigo-500 transition-all duration-500"
              style={{ width: `${isProcessing ? Math.max(progress, 30) : 100}%` }}
            />
          </div>
        </div>
      )}
    </div>
  );
}
