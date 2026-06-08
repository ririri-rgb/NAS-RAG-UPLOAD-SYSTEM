import { beforeEach, describe, expect, it, vi } from 'vitest';
import { http, HttpResponse } from 'msw';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Toaster } from 'react-hot-toast';
import { renderWithProviders } from './test-utils';
import { DeletedDocumentsPage } from '../pages/DeletedDocumentsPage';
import { Sidebar } from '../components/layout/Sidebar';
import { useAuthStore } from '../stores/authStore';
import { server } from '../mocks/server';

const deletedDocument = {
  document_id: '55555555-5555-5555-5555-555555555555',
  file_name: 'deleted_report.pdf',
  status: 'completed',
  title: '削除済みレポート',
  summary: '削除済み一覧に表示される文書です。',
  department: '管理部',
  document_type: '報告書',
  suggested_filename: '削除済みレポート.pdf',
  keywords: ['削除済み'],
  customer_names: [],
  project_names: [],
  created_at: '2026-05-01T10:00:00Z',
  updated_at: '2026-05-02T10:00:00Z',
  deleted_at: '2026-05-03T10:00:00Z',
  deleted_by: '00000000-0000-0000-0000-000000000001',
};

describe('DeletedDocumentsPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    useAuthStore.setState({
      accessToken: 'mock-token',
      isAuthenticated: true,
      user: {
        id: '00000000-0000-0000-0000-000000000001',
        username: 'admin',
        role: 'admin',
        is_active: true,
        created_at: '2026-01-01T00:00:00Z',
      },
    });
  });

  it('renders deleted documents for admin', async () => {
    renderWithProviders(<DeletedDocumentsPage />);

    await waitFor(() => {
      expect(screen.getByText('削除済みレポート')).toBeInTheDocument();
    });
    expect(screen.getByText('削除済み一覧に表示される文書です。')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /復元/ })).toBeInTheDocument();
  });

  it('restores a deleted document and removes it from the list', async () => {
    const user = userEvent.setup();
    const restoredIds = new Set<string>();
    const restoreSpy = vi.fn();
    vi.spyOn(window, 'confirm').mockReturnValue(true);

    server.use(
      http.get('/api/admin/documents/deleted', async () => HttpResponse.json(
        restoredIds.has(deletedDocument.document_id) ? [] : [deletedDocument]
      )),
      http.post('/api/admin/documents/:id/restore', async ({ params }) => {
        restoreSpy(params.id);
        restoredIds.add(String(params.id));
        return HttpResponse.json({ document_id: params.id, status: 'completed' });
      })
    );

    renderWithProviders(
      <>
        <DeletedDocumentsPage />
        <Toaster />
      </>
    );

    await waitFor(() => {
      expect(screen.getByText('削除済みレポート')).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /復元/ }));

    await waitFor(() => {
      expect(restoreSpy).toHaveBeenCalledWith(deletedDocument.document_id);
      expect(screen.queryByText('削除済みレポート')).not.toBeInTheDocument();
      expect(screen.getByText('文書を復元しました')).toBeInTheDocument();
    });
  });

  it('purges a deleted document after double confirmation and removes it from the list', async () => {
    const user = userEvent.setup();
    const purgedIds = new Set<string>();
    const purgeSpy = vi.fn();
    vi.spyOn(window, 'confirm')
      .mockReturnValueOnce(true)
      .mockReturnValueOnce(true);

    server.use(
      http.get('/api/admin/documents/deleted', async () => HttpResponse.json(
        purgedIds.has(deletedDocument.document_id) ? [] : [deletedDocument]
      )),
      http.delete('/api/admin/documents/:id/purge', async ({ params }) => {
        purgeSpy(params.id);
        purgedIds.add(String(params.id));
        return new HttpResponse(null, { status: 204 });
      })
    );

    renderWithProviders(
      <>
        <DeletedDocumentsPage />
        <Toaster />
      </>
    );

    await waitFor(() => {
      expect(screen.getByText('削除済みレポート')).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /完全削除/ }));

    await waitFor(() => {
      expect(purgeSpy).toHaveBeenCalledWith(deletedDocument.document_id);
      expect(screen.queryByText('削除済みレポート')).not.toBeInTheDocument();
      expect(screen.getByText('文書を完全削除しました')).toBeInTheDocument();
    });
  });

  it('shows purge error message when purge fails', async () => {
    const user = userEvent.setup();
    vi.spyOn(window, 'confirm')
      .mockReturnValueOnce(true)
      .mockReturnValueOnce(true);
    server.use(
      http.delete('/api/admin/documents/:id/purge', async () => HttpResponse.json(
        { detail: '完全削除に失敗しました' },
        { status: 500 }
      ))
    );

    renderWithProviders(
      <>
        <DeletedDocumentsPage />
        <Toaster />
      </>
    );

    await waitFor(() => {
      expect(screen.getByText('削除済みレポート')).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /完全削除/ }));

    await waitFor(() => {
      expect(screen.getByText('完全削除に失敗しました')).toBeInTheDocument();
    });
  });

  it('does not show purge button for regular users', async () => {
    useAuthStore.setState({
      accessToken: 'mock-token',
      isAuthenticated: true,
      user: {
        id: '00000000-0000-0000-0000-000000000002',
        username: 'user',
        role: 'user',
        is_active: true,
        created_at: '2026-01-01T00:00:00Z',
      },
    });

    renderWithProviders(<DeletedDocumentsPage />);

    await waitFor(() => {
      expect(screen.getByText('削除済みレポート')).toBeInTheDocument();
    });
    expect(screen.queryByRole('button', { name: /完全削除/ })).not.toBeInTheDocument();
  });

  it('shows conflict message when restore returns 409', async () => {
    const user = userEvent.setup();
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    server.use(
      http.post('/api/admin/documents/:id/restore', async () => HttpResponse.json(
        { detail: '同一ファイルが既に登録されているため復元できません' },
        { status: 409 }
      ))
    );

    renderWithProviders(
      <>
        <DeletedDocumentsPage />
        <Toaster />
      </>
    );

    await waitFor(() => {
      expect(screen.getByText('削除済みレポート')).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /復元/ }));

    await waitFor(() => {
      expect(screen.getByText('同一ファイルが既に登録されているため復元できません')).toBeInTheDocument();
    });
  });

  it('shows admin link for admins', () => {
    renderWithProviders(<Sidebar />);

    expect(screen.getByText('削除済み文書')).toBeInTheDocument();
  });

  it('does not show admin link for regular users', () => {
    useAuthStore.setState({
      accessToken: 'mock-token',
      isAuthenticated: true,
      user: {
        id: '00000000-0000-0000-0000-000000000002',
        username: 'user',
        role: 'user',
        is_active: true,
        created_at: '2026-01-01T00:00:00Z',
      },
    });
    renderWithProviders(<Sidebar />);

    expect(screen.queryByText('削除済み文書')).not.toBeInTheDocument();
  });
});
