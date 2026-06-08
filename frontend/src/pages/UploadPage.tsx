import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import toast from 'react-hot-toast';
import { PageHeader } from '../components/common/PageHeader';
import { UploadDropzone } from '../components/upload/UploadDropzone';
import { UploadProgress } from '../components/upload/UploadProgress';
import { ProcessingSkeleton } from '../components/upload/ProcessingSkeleton';
import { SummaryPanel } from '../components/upload/SummaryPanel';
import { MetadataEditor } from '../components/upload/MetadataEditor';
import { useUploadStore } from '../stores/uploadStore';
import { useUploadMutation, useStatusPolling, useDocumentQuery, useCommitMutation } from '../hooks/useDocuments';
import { isReady, isFailed, isProcessing } from '../utils/status';

export function UploadPage() {
  const navigate = useNavigate();
  const uploadStore = useUploadStore();
  const uploadMutation = useUploadMutation();
  const commitMutation = useCommitMutation();

  // Poll status while processing
  const statusQuery = useStatusPolling(
    isProcessing(uploadStore.status) ? uploadStore.documentId : null
  );

  // Fetch full document when ready
  const documentQuery = useDocumentQuery(
    isReady(uploadStore.status) ? uploadStore.documentId ?? undefined : undefined
  );

  // Update store when polling returns new status
  useEffect(() => {
    if (!statusQuery.data) return;
    const { status, progress } = statusQuery.data;
    uploadStore.updateStatus(status, progress);

    if (isFailed(status)) {
      toast.error('文書の解析に失敗しました');
    }
  }, [statusQuery.data]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleFileSelect = (file: File) => {
    uploadStore.setFile(file);
    uploadMutation.mutate(file);
  };

  const handleCommit = (editedData: {
    selected_title: string;
    summary: string;
    department: string | null;
    document_type: string | null;
    keywords: string[];
    project_names: string[];
    customer_names: string[];
    entities: import('../types/document').Entity[];
    products_or_equipments: string[];
    suggested_filename: string | null;
  }) => {
    if (!uploadStore.documentId) return;
    commitMutation.mutate(
      {
        documentId: uploadStore.documentId,
        request: { metadata: editedData },
      },
      {
        onSuccess: () => {
          toast.success('メタデータを確定しました');
          uploadStore.reset();
          navigate('/documents');
        },
        onError: () => {
          toast.error('メタデータの確定に失敗しました');
        },
      }
    );
  };

  const handleReset = () => {
    uploadStore.reset();
  };

  const showDropzone = uploadStore.status === 'idle';
  const showProgress = isProcessing(uploadStore.status);
  const showSkeleton = isProcessing(uploadStore.status) && uploadStore.status !== 'uploading';
  const showReady = isReady(uploadStore.status) && documentQuery.data;
  const showFailed = isFailed(uploadStore.status);
  const summaryLabel = documentQuery.data?.mimeType?.startsWith('image/') ? '内容説明' : undefined;

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="文書アップロード"
        description="ファイルをアップロードすると、AIが自動でメタデータと要約を生成します"
      />

      <div className="space-y-5">
        {/* Step 1: File selection */}
        {showDropzone && (
          <UploadDropzone
            onFileSelect={handleFileSelect}
            disabled={uploadMutation.isPending}
          />
        )}

        {/* Step 2: Upload progress / Processing */}
        {showProgress && uploadStore.file && (
          <UploadProgress
            filename={uploadStore.file.name}
            status={uploadStore.status}
            progress={uploadStore.progress}
          />
        )}

        {/* Step 3: Skeleton while LLM processes */}
        {showSkeleton && <ProcessingSkeleton />}

        {/* Step 4: Ready — show summary + metadata editor */}
        {showReady && documentQuery.data && (
          <>
            <SummaryPanel summary={documentQuery.data.summary} label={summaryLabel} />
            <MetadataEditor
              document={documentQuery.data}
              onCommit={handleCommit}
              isCommitting={commitMutation.isPending}
            />
          </>
        )}

        {/* Error state */}
        {showFailed && (
          <div className="space-y-4 rounded-xl border border-red-500/20 bg-red-500/5 p-6 text-center">
            <p className="text-sm text-red-300">
              {uploadStore.errorMessage ?? '文書の解析中にエラーが発生しました'}
            </p>
            <button
              type="button"
              onClick={handleReset}
              className="rounded-lg bg-slate-800 px-4 py-2 text-sm text-slate-300 transition hover:bg-slate-700"
            >
              やり直す
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
