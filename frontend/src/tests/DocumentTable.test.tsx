import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderWithProviders } from './test-utils';
import { DocumentTable } from '../components/documents/DocumentTable';
import type { DocumentListItem } from '../types/document';

const navigateMock = vi.fn();

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual<typeof import('react-router-dom')>('react-router-dom');
  return {
    ...actual,
    useNavigate: () => navigateMock,
  };
});

const item: DocumentListItem = {
  id: '11111111-1111-1111-1111-111111111111',
  filename: 'sample_report.pdf',
  status: 'completed',
  title: '品質管理月次レポート 2026年5月',
  summary: '2026年5月の品質管理活動をまとめたレポートです。',
  department: '品質保証部',
  document_type: '報告書',
  suggested_filename: '2026年5月_品質管理月次レポート_品質保証部.pdf',
  keywords: ['品質管理', '月次レポート'],
  customer_names: ['A社'],
  project_names: ['品質改善プロジェクト'],
  created_at: '2026-05-20T10:00:00Z',
  updated_at: '2026-05-20T10:05:00Z',
};

describe('DocumentTable', () => {
  beforeEach(() => {
    navigateMock.mockClear();
  });

  it('navigates to document detail from the detail button', async () => {
    const user = userEvent.setup();
    renderWithProviders(<DocumentTable items={[item]} />);

    await user.click(screen.getByRole('button', { name: '品質管理月次レポート 2026年5月の詳細' }));

    expect(navigateMock).toHaveBeenCalledWith('/documents/11111111-1111-1111-1111-111111111111');
  });

  it('shows delete button and calls onDelete without navigating', async () => {
    const user = userEvent.setup();
    const onDelete = vi.fn();
    renderWithProviders(<DocumentTable items={[item]} onDelete={onDelete} />);

    await user.click(screen.getByRole('button', { name: '品質管理月次レポート 2026年5月を削除' }));

    expect(onDelete).toHaveBeenCalledWith(item);
    expect(navigateMock).not.toHaveBeenCalled();
  });
});
