import { create } from 'zustand';
import type { DocumentStatus } from '../types/document';

type UploadStatus = 'idle' | DocumentStatus;

interface UploadState {
  file: File | null;
  jobId: string | null;
  documentId: string | null;
  status: UploadStatus;
  progress: number;
  errorMessage: string | null;
  setFile: (file: File) => void;
  setUploading: () => void;
  setProcessing: (documentId: string, jobId: string) => void;
  updateStatus: (status: DocumentStatus, progress: number) => void;
  setError: (message: string) => void;
  reset: () => void;
}

export const useUploadStore = create<UploadState>()((set) => ({
  file: null,
  jobId: null,
  documentId: null,
  status: 'idle',
  progress: 0,
  errorMessage: null,
  setFile: (file) => set({ file, status: 'idle', errorMessage: null }),
  setUploading: () => set({ status: 'uploading', progress: 0 }),
  setProcessing: (documentId, jobId) =>
    set({ documentId, jobId, status: 'processing' }),
  updateStatus: (status, progress) => set({ status, progress }),
  setError: (message) => set({ status: 'failed', errorMessage: message }),
  reset: () =>
    set({
      file: null,
      jobId: null,
      documentId: null,
      status: 'idle',
      progress: 0,
      errorMessage: null,
    }),
}));
