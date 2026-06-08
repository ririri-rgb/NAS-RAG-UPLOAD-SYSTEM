import { describe, it, expect, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderWithProviders } from './test-utils';
import { DocumentsPage } from '../pages/DocumentsPage';
import { server } from '../mocks/server';

describe('DocumentsPage', () => {
  it('renders the page title', () => {
    renderWithProviders(<DocumentsPage />);

    expect(screen.getByText('文書一覧')).toBeInTheDocument();
  });

  it('renders document list from MSW mock', async () => {
    renderWithProviders(<DocumentsPage />);

    await waitFor(() => {
      expect(screen.getByText('品質管理月次レポート 2026年5月')).toBeInTheDocument();
    });

    expect(screen.getByText('B社向け提案書')).toBeInTheDocument();
    expect(screen.getByText('開発部門定例会議議事録')).toBeInTheDocument();
    expect(screen.getByText('2026年5月の品質管理活動をまとめたレポートです。')).toBeInTheDocument();
    expect(screen.getByText('推奨: 2026年5月_品質管理月次レポート_品質保証部.pdf')).toBeInTheDocument();
    expect(screen.getByText('品質管理')).toBeInTheDocument();
    expect(screen.getByText('A社')).toBeInTheDocument();
    expect(screen.queryByText('【Phase2 Backend未実装】')).not.toBeInTheDocument();
  });

  it('renders filter controls', () => {
    renderWithProviders(<DocumentsPage />);

    expect(screen.getByText('全部署')).toBeInTheDocument();
    expect(screen.getByText('全文書タイプ')).toBeInTheDocument();
    expect(screen.getByPlaceholderText('顧客名で検索...')).toBeInTheDocument();
  });

  it('deletes a document after confirmation and removes it from the list', async () => {
    const user = userEvent.setup();
    const deletedIds = new Set<string>();
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);
    const deleteSpy = vi.fn();

    server.use(
      http.get('/api/documents', async () => HttpResponse.json(
        deletedIds.has('11111111-1111-1111-1111-111111111111')
          ? []
          : [
              {
                document_id: '11111111-1111-1111-1111-111111111111',
                file_name: 'sample_report.pdf',
                status: 'completed',
                title: '削除対象レポート',
                summary: '削除テスト用の要約です。',
                department: '品質保証部',
                document_type: '報告書',
                suggested_filename: '削除対象レポート.pdf',
                keywords: ['削除'],
                customer_names: [],
                project_names: [],
                created_at: '2026-05-20T10:00:00Z',
                updated_at: '2026-05-20T10:05:00Z',
              },
            ]
      )),
      http.delete('/api/documents/:id', async ({ params }) => {
        deleteSpy(params.id);
        deletedIds.add(String(params.id));
        return new HttpResponse(null, { status: 204 });
      })
    );

    renderWithProviders(<DocumentsPage />);

    await waitFor(() => {
      expect(screen.getByText('削除対象レポート')).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: '削除対象レポートを削除' }));

    expect(confirmSpy).toHaveBeenCalled();
    await waitFor(() => {
      expect(deleteSpy).toHaveBeenCalledWith('11111111-1111-1111-1111-111111111111');
      expect(screen.queryByText('削除対象レポート')).not.toBeInTheDocument();
    });

    confirmSpy.mockRestore();
  });
});
