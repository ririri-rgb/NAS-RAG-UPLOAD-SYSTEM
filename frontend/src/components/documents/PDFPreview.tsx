import { useEffect, useState } from 'react';
import { FileText } from 'lucide-react';
import { getDocumentPreviewBlob, getDocumentTextPreview } from '../../api/documents';

interface PDFPreviewProps {
  documentId: string;
  filename: string;
  fileSize: number;
  mimeType: string | null;
}

export function PDFPreview({ documentId, filename, fileSize, mimeType }: PDFPreviewProps) {
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [textPreview, setTextPreview] = useState<string | null>(null);
  const isVisualPreview = mimeType === 'application/pdf' || mimeType?.startsWith('image/');
  const isTextPreview =
    mimeType === 'text/plain'
    || mimeType === 'text/csv'
    || mimeType === 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    || mimeType === 'application/vnd.openxmlformats-officedocument.presentationml.presentation'
    || mimeType === 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';
  const [isLoading, setIsLoading] = useState(isVisualPreview || isTextPreview);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isVisualPreview) return undefined;

    let objectUrl: string | null = null;
    let cancelled = false;
    setIsLoading(true);
    setError(null);

    getDocumentPreviewBlob(documentId)
      .then((blob) => {
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        setPreviewUrl(objectUrl);
      })
      .catch(() => {
        if (!cancelled) setError('ファイルプレビューの取得に失敗しました');
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [documentId, isVisualPreview]);

  useEffect(() => {
    if (!isTextPreview || isVisualPreview) return undefined;

    let cancelled = false;
    setIsLoading(true);
    setError(null);
    setTextPreview(null);

    getDocumentTextPreview(documentId)
      .then((text) => {
        if (!cancelled) setTextPreview(text || '抽出テキストはまだありません。');
      })
      .catch(() => {
        if (!cancelled) setError('抽出テキストプレビューの取得に失敗しました');
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [documentId, isTextPreview, isVisualPreview]);

  if (!isVisualPreview && !isTextPreview) {
    return (
      <div className="flex min-h-[520px] flex-col items-center justify-center rounded-xl border border-slate-700 bg-slate-900/50 p-12">
        <FileText className="mb-3 h-12 w-12 text-slate-600" />
        <p className="text-sm text-slate-500">プレビュー未対応</p>
        <p className="mt-1 text-xs text-slate-600">{filename}</p>
        <p className="mt-1 text-xs text-slate-600">{(fileSize / 1024).toFixed(1)} KB</p>
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-xl border border-slate-700 bg-slate-950">
      <div className="border-b border-slate-800 px-4 py-3">
        <p className="truncate text-sm font-medium text-slate-200">{filename}</p>
        <p className="mt-1 text-xs text-slate-500">{(fileSize / 1024).toFixed(1)} KB</p>
      </div>
      <div className="h-[620px] bg-slate-900">
        {isLoading && (
          <div className="flex h-full items-center justify-center text-sm text-slate-500">
            プレビューを読み込み中...
          </div>
        )}
        {error && (
          <div className="flex h-full items-center justify-center text-sm text-red-300">
            {error}
          </div>
        )}
        {previewUrl && !isLoading && !error && mimeType === 'application/pdf' && (
          <iframe
            src={previewUrl}
            title={`${filename}のPDFプレビュー`}
            className="h-full w-full border-0"
          />
        )}
        {previewUrl && !isLoading && !error && mimeType?.startsWith('image/') && (
          <div className="flex h-full items-center justify-center overflow-auto p-4">
            <img
              src={previewUrl}
              alt={`${filename}の画像プレビュー`}
              className="max-h-full max-w-full object-contain"
            />
          </div>
        )}
        {textPreview && !isLoading && !error && (
          <pre className="h-full overflow-auto whitespace-pre-wrap p-4 text-sm leading-6 text-slate-300">
            {textPreview}
          </pre>
        )}
      </div>
    </div>
  );
}
