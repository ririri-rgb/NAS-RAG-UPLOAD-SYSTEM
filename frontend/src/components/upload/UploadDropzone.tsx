import { useCallback } from 'react';
import { useDropzone } from 'react-dropzone';
import { Upload, FileUp } from 'lucide-react';
import { ALLOWED_EXTENSIONS, MAX_FILE_SIZE_BYTES } from '../../utils/constants';
import toast from 'react-hot-toast';

interface UploadDropzoneProps {
  onFileSelect: (file: File) => void;
  disabled?: boolean;
}

export function UploadDropzone({ onFileSelect, disabled }: UploadDropzoneProps) {
  const onDrop = useCallback(
    (acceptedFiles: File[]) => {
      const file = acceptedFiles[0];
      if (!file) return;

      const ext = '.' + file.name.split('.').pop()?.toLowerCase();
      if (!ALLOWED_EXTENSIONS.includes(ext)) {
        toast.error(`サポートされていないファイル形式です: ${ext}`);
        return;
      }
      if (file.size > MAX_FILE_SIZE_BYTES) {
        toast.error('ファイルサイズが上限（50MB）を超えています');
        return;
      }
      onFileSelect(file);
    },
    [onFileSelect]
  );

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    multiple: false,
    disabled,
    accept: {
      'application/pdf': ['.pdf'],
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'],
      'application/vnd.openxmlformats-officedocument.presentationml.presentation': ['.pptx'],
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
      'image/png': ['.png'],
      'image/jpeg': ['.jpg', '.jpeg'],
      'text/plain': ['.txt'],
      'text/csv': ['.csv'],
    },
  });

  return (
    <div
      {...getRootProps()}
      className={`flex cursor-pointer flex-col items-center justify-center gap-4 rounded-2xl border-2 border-dashed p-12 transition ${
        disabled
          ? 'cursor-not-allowed border-slate-700 bg-slate-900/50 opacity-50'
          : isDragActive
            ? 'border-indigo-400 bg-indigo-500/5'
            : 'border-slate-700 bg-slate-900/50 hover:border-indigo-500/50 hover:bg-slate-900'
      }`}
    >
      <input {...getInputProps()} />
      <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-indigo-500/10">
        {isDragActive ? (
          <FileUp className="h-8 w-8 text-indigo-400" />
        ) : (
          <Upload className="h-8 w-8 text-indigo-400" />
        )}
      </div>
      <div className="text-center">
        <p className="text-sm font-medium text-slate-200">
          {isDragActive ? 'ここにドロップ' : 'ファイルをドラッグ＆ドロップ'}
        </p>
        <p className="mt-1 text-xs text-slate-500">
          またはクリックしてファイルを選択（PDF, Word, PowerPoint, Excel, PNG, JPG, TXT, CSV / 最大50MB）
        </p>
      </div>
    </div>
  );
}
