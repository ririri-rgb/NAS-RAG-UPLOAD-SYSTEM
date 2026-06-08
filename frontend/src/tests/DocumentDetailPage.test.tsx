import { describe, it, expect, vi, beforeEach } from 'vitest';
import { http, HttpResponse } from 'msw';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Toaster } from 'react-hot-toast';
import { renderWithProviders } from './test-utils';
import { DocumentDetailPage } from '../pages/DocumentDetailPage';
import { server } from '../mocks/server';

const navigateMock = vi.fn();

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual<typeof import('react-router-dom')>('react-router-dom');
  return {
    ...actual,
    useNavigate: () => navigateMock,
    useParams: () => ({ id: '11111111-1111-1111-1111-111111111111' }),
  };
});

describe('DocumentDetailPage delete', () => {
  beforeEach(() => {
    navigateMock.mockClear();
    vi.restoreAllMocks();
  });

  it('deletes a document and navigates back to documents list', async () => {
    const user = userEvent.setup();
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);
    const deleteSpy = vi.fn();
    server.use(
      http.delete('/api/documents/:id', async ({ params }) => {
        deleteSpy(params.id);
        return new HttpResponse(null, { status: 204 });
      })
    );

    renderWithProviders(
      <>
        <DocumentDetailPage />
        <Toaster />
      </>
    );

    await waitFor(() => {
      expect(screen.getByText('品質管理月次レポート 2026年5月')).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: '削除' }));

    expect(confirmSpy).toHaveBeenCalled();
    await waitFor(() => {
      expect(deleteSpy).toHaveBeenCalledWith('11111111-1111-1111-1111-111111111111');
      expect(navigateMock).toHaveBeenCalledWith('/documents');
    });
  });

  it('shows an error toast when delete fails', async () => {
    const user = userEvent.setup();
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    server.use(
      http.delete('/api/documents/:id', async () => (
        HttpResponse.json({ detail: 'delete failed' }, { status: 500 })
      ))
    );

    renderWithProviders(
      <>
        <DocumentDetailPage />
        <Toaster />
      </>
    );

    await waitFor(() => {
      expect(screen.getByText('品質管理月次レポート 2026年5月')).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: '削除' }));

    await waitFor(() => {
      expect(screen.getByText('文書の削除に失敗しました')).toBeInTheDocument();
      expect(navigateMock).not.toHaveBeenCalled();
    });
  });
});
