import { afterEach, describe, it, expect } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { renderWithProviders } from './test-utils';
import { UploadPage } from '../pages/UploadPage';
import { server } from '../mocks/server';
import { useUploadStore } from '../stores/uploadStore';

afterEach(() => {
  useUploadStore.getState().reset();
});

describe('UploadPage', () => {
  it('renders the dropzone in idle state', () => {
    renderWithProviders(<UploadPage />);

    expect(screen.getByText('文書アップロード')).toBeInTheDocument();
    expect(
      screen.getByText('ファイルをドラッグ＆ドロップ')
    ).toBeInTheDocument();
  });

  it('shows file format instructions', () => {
    renderWithProviders(<UploadPage />);

    expect(
      screen.getByText(/PDF, Word, PowerPoint, Excel, PNG, JPG, TXT, CSV/)
    ).toBeInTheDocument();
  });

  it('sets upload accept extensions for all supported formats', () => {
    const { container } = renderWithProviders(<UploadPage />);
    const input = container.querySelector('input[type="file"]') as HTMLInputElement;

    expect(input.getAttribute('accept')).toContain('.pdf');
    expect(input.getAttribute('accept')).toContain('.docx');
    expect(input.getAttribute('accept')).toContain('.pptx');
    expect(input.getAttribute('accept')).toContain('.xlsx');
    expect(input.getAttribute('accept')).toContain('.png');
    expect(input.getAttribute('accept')).toContain('.jpg');
    expect(input.getAttribute('accept')).toContain('.jpeg');
    expect(input.getAttribute('accept')).toContain('.txt');
    expect(input.getAttribute('accept')).toContain('.csv');
  });

  it('starts analyze after upload and shows real generated metadata', async () => {
    const user = userEvent.setup();
    let analyzeCalled = false;

    server.use(
      http.post('/api/upload', async () => HttpResponse.json({
        upload_id: '11111111-1111-1111-1111-111111111111',
        file_name: 'sample_report.pdf',
      }, { status: 201 })),
      http.post('/api/analyze/:id', async () => {
        analyzeCalled = true;
        return HttpResponse.json({ status: 'processing' }, { status: 202 });
      }),
      http.get('/api/status/:id', async ({ params }) => HttpResponse.json({
        document_id: params.id,
        status: 'completed',
        progress: 100,
      })),
      http.get('/api/documents/:id', async ({ params }) => HttpResponse.json({
        id: params.id,
        filename: 'sample_report.pdf',
        original_filename: 'sample_report.pdf',
        file_size: 102400,
        mime_type: 'application/pdf',
        status: 'completed',
        progress: 100,
        title: '品質管理月次レポート 2026年5月',
        summary: '本レポートは2026年5月の品質管理活動をまとめたものです。',
        department: '品質保証部',
        document_type: '報告書',
        suggested_filename: '2026年5月_品質管理月次レポート_品質保証部.pdf',
        metadata_json: {
          keywords: ['品質管理'],
          entities: [],
          project_names: [],
          customer_names: [],
          products_or_equipments: [],
        },
        uploaded_by: '00000000-0000-0000-0000-000000000001',
        created_at: '2026-05-20T10:00:00Z',
        updated_at: '2026-05-20T10:05:00Z',
      }))
    );

    const { container } = renderWithProviders(<UploadPage />);
    const input = container.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(['%PDF-1.4 test'], 'sample_report.pdf', { type: 'application/pdf' });

    await user.upload(input, file);

    await waitFor(() => {
      expect(analyzeCalled).toBe(true);
    });
    await waitFor(() => {
      expect(screen.getAllByText('本レポートは2026年5月の品質管理活動をまとめたものです。').length).toBeGreaterThan(0);
    });
    expect(screen.getByDisplayValue('2026年5月_品質管理月次レポート_品質保証部.pdf')).toBeInTheDocument();
  });

  it('shows image descriptions with the image-specific label', async () => {
    const user = userEvent.setup();

    server.use(
      http.post('/api/upload', async () => HttpResponse.json({
        upload_id: '33333333-3333-3333-3333-333333333333',
        file_name: 'photo.png',
      }, { status: 201 })),
      http.post('/api/analyze/:id', async () => HttpResponse.json({ status: 'processing' }, { status: 202 })),
      http.get('/api/status/:id', async ({ params }) => HttpResponse.json({
        document_id: params.id,
        status: 'completed',
        progress: 100,
      })),
      http.get('/api/documents/:id', async ({ params }) => HttpResponse.json({
        id: params.id,
        filename: 'photo.png',
        original_filename: 'photo.png',
        file_size: 2048,
        mime_type: 'image/png',
        status: 'completed',
        progress: 100,
        title: '画像ファイル',
        summary: 'この画像から文字情報は検出されませんでした。画像内容説明にはVision対応モデルが必要です。',
        department: 'unknown',
        document_type: '画像',
        suggested_filename: '画像ファイル.png',
        metadata_json: {
          keywords: ['画像', 'OCR未検出'],
          entities: [],
          project_names: [],
          customer_names: [],
          products_or_equipments: [],
        },
        uploaded_by: '00000000-0000-0000-0000-000000000001',
        created_at: '2026-05-20T10:00:00Z',
        updated_at: '2026-05-20T10:05:00Z',
      }))
    );

    const { container } = renderWithProviders(<UploadPage />);
    const input = container.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(['fake image'], 'photo.png', { type: 'image/png' });

    await user.upload(input, file);

    expect(await screen.findByText('内容説明')).toBeInTheDocument();
    expect(
      screen.getAllByText('この画像から文字情報は検出されませんでした。画像内容説明にはVision対応モデルが必要です。').length
    ).toBeGreaterThan(0);
    expect(screen.queryByText('メタデータの自動生成に失敗しました。')).not.toBeInTheDocument();
  });

  it('does not render backend metadata failure text as the summary', async () => {
    const user = userEvent.setup();

    server.use(
      http.post('/api/upload', async () => HttpResponse.json({
        upload_id: '44444444-4444-4444-4444-444444444444',
        file_name: 'fallback_report.pdf',
      }, { status: 201 })),
      http.post('/api/analyze/:id', async () => HttpResponse.json({ status: 'processing' }, { status: 202 })),
      http.get('/api/status/:id', async ({ params }) => HttpResponse.json({
        document_id: params.id,
        status: 'completed',
        progress: 100,
      })),
      http.get('/api/documents/:id', async ({ params }) => HttpResponse.json({
        id: params.id,
        filename: 'fallback_report.pdf',
        original_filename: 'fallback_report.pdf',
        file_size: 102400,
        mime_type: 'application/pdf',
        status: 'completed',
        progress: 100,
        title: '抽出文書',
        summary: 'メタデータの自動生成に失敗しました。',
        department: 'unknown',
        document_type: '調査資料',
        suggested_filename: '採用面接評価ガイド.pdf',
        metadata_json: {
          keywords: [],
          entities: [],
          project_names: [],
          customer_names: [],
          products_or_equipments: [],
        },
        uploaded_by: '00000000-0000-0000-0000-000000000001',
        created_at: '2026-05-20T10:00:00Z',
        updated_at: '2026-05-20T10:05:00Z',
      }))
    );

    const { container } = renderWithProviders(<UploadPage />);
    const input = container.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(['%PDF-1.4 test'], 'fallback_report.pdf', { type: 'application/pdf' });

    await user.upload(input, file);

    await waitFor(() => {
      expect(
        screen.getAllByText('要約を生成できませんでしたが、テキスト抽出とファイル名推薦は完了しています。').length
      ).toBeGreaterThan(0);
    });
    expect(screen.queryByText('メタデータの自動生成に失敗しました。')).not.toBeInTheDocument();
  });

  it('commits edited metadata through the real API path', async () => {
    const user = userEvent.setup();
    let committedPayload: any = null;

    server.use(
      http.post('/api/upload', async () => HttpResponse.json({
        upload_id: '22222222-2222-2222-2222-222222222222',
        file_name: 'sample_report.pdf',
      }, { status: 201 })),
      http.post('/api/analyze/:id', async () => HttpResponse.json({ status: 'processing' }, { status: 202 })),
      http.get('/api/status/:id', async ({ params }) => HttpResponse.json({
        document_id: params.id,
        status: 'completed',
        progress: 100,
      })),
      http.get('/api/documents/:id', async ({ params }) => HttpResponse.json({
        id: params.id,
        filename: 'sample_report.pdf',
        original_filename: 'sample_report.pdf',
        file_size: 102400,
        mime_type: 'application/pdf',
        status: 'completed',
        progress: 100,
        title: '品質管理月次レポート 2026年5月',
        summary: '本レポートは2026年5月の品質管理活動をまとめたものです。',
        department: '品質保証部',
        document_type: '報告書',
        suggested_filename: '2026年5月_品質管理月次レポート_品質保証部.pdf',
        metadata_json: {
          keywords: ['品質管理'],
          entities: [{ name: '製品A', entity_type: 'product' }],
          project_names: ['品質改善プロジェクト'],
          customer_names: ['A社'],
          products_or_equipments: ['製品A'],
        },
        uploaded_by: '00000000-0000-0000-0000-000000000001',
        created_at: '2026-05-20T10:00:00Z',
        updated_at: '2026-05-20T10:05:00Z',
      })),
      http.put('/api/documents/:id/metadata/commit', async ({ request, params }) => {
        committedPayload = await request.json();
        return HttpResponse.json({ document_id: params.id, status: 'final' });
      })
    );

    const { container } = renderWithProviders(<UploadPage />);
    const input = container.querySelector('input[type="file"]') as HTMLInputElement;
    const file = new File(['%PDF-1.4 test'], 'sample_report.pdf', { type: 'application/pdf' });

    await user.upload(input, file);

    const titleInput = await screen.findByDisplayValue('品質管理月次レポート 2026年5月');
    await user.clear(titleInput);
    await user.type(titleInput, '編集済みタイトル');

    const filenameInput = screen.getByDisplayValue('2026年5月_品質管理月次レポート_品質保証部.pdf');
    await user.clear(filenameInput);
    await user.type(filenameInput, 'edited_filename.pdf');

    await user.click(screen.getByRole('button', { name: '承認して保存' }));

    await waitFor(() => {
      expect(committedPayload).not.toBeNull();
    });
    expect(committedPayload.metadata.selected_title).toBe('編集済みタイトル');
    expect(committedPayload.metadata.suggested_filename).toBe('edited_filename.pdf');
    expect(committedPayload.metadata.keywords).toEqual(['品質管理']);
    expect(committedPayload.metadata.products_or_equipments).toEqual(['製品A']);
  });
});
