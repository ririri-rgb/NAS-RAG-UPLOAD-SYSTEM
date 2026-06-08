import { beforeEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import { renderWithProviders } from './test-utils';
import { PDFPreview } from '../components/documents/PDFPreview';

describe('PDFPreview', () => {
  beforeEach(() => {
    Object.defineProperty(URL, 'createObjectURL', {
      configurable: true,
      value: vi.fn(() => 'blob:preview-url'),
    });
    Object.defineProperty(URL, 'revokeObjectURL', {
      configurable: true,
      value: vi.fn(),
    });
  });

  it('renders an iframe for PDF preview loaded from the API', async () => {
    renderWithProviders(
      <PDFPreview
        documentId="11111111-1111-1111-1111-111111111111"
        filename="sample_report.pdf"
        fileSize={102400}
        mimeType="application/pdf"
      />
    );

    await waitFor(() => {
      expect(screen.getByTitle('sample_report.pdfのPDFプレビュー')).toBeInTheDocument();
    });
    expect(screen.getByTitle('sample_report.pdfのPDFプレビュー')).toHaveAttribute('src', 'blob:preview-url');
  });

  it('renders an image preview for image files', async () => {
    renderWithProviders(
      <PDFPreview
        documentId="11111111-1111-1111-1111-111111111111"
        filename="sample.png"
        fileSize={1024}
        mimeType="image/png"
      />
    );

    await waitFor(() => {
      expect(screen.getByAltText('sample.pngの画像プレビュー')).toBeInTheDocument();
    });
    expect(screen.getByAltText('sample.pngの画像プレビュー')).toHaveAttribute('src', 'blob:preview-url');
  });

  it('renders extracted text preview for office and text files', async () => {
    renderWithProviders(
      <PDFPreview
        documentId="11111111-1111-1111-1111-111111111111"
        filename="sample.docx"
        fileSize={1024}
        mimeType="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
      />
    );

    await waitFor(() => {
      expect(screen.getByText('抽出テキストプレビュー本文')).toBeInTheDocument();
    });
  });

  it('shows unsupported preview for unsupported files', () => {
    renderWithProviders(
      <PDFPreview
        documentId="11111111-1111-1111-1111-111111111111"
        filename="sample.bin"
        fileSize={1024}
        mimeType="application/octet-stream"
      />
    );

    expect(screen.getByText('プレビュー未対応')).toBeInTheDocument();
  });
});
