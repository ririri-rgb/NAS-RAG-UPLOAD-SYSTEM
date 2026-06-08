import { describe, it, expect } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderWithProviders } from './test-utils';
import { ChatPage } from '../pages/ChatPage';

describe('ChatPage', () => {
  it('renders chat input and send button', () => {
    renderWithProviders(<ChatPage />);

    expect(screen.getByText('RAGチャット')).toBeInTheDocument();
    expect(
      screen.getByPlaceholderText('文書について質問してください...')
    ).toBeInTheDocument();
    expect(screen.getByText('送信')).toBeInTheDocument();
  });

  it('shows empty state message', () => {
    renderWithProviders(<ChatPage />);

    expect(screen.getByText('質問を入力してください')).toBeInTheDocument();
  });

  it('disables send button when input is empty', () => {
    renderWithProviders(<ChatPage />);

    const sendButton = screen.getByText('送信').closest('button');
    expect(sendButton).toBeDisabled();
  });

  it('enables send button when text is entered', async () => {
    const user = userEvent.setup();
    renderWithProviders(<ChatPage />);

    await user.type(
      screen.getByPlaceholderText('文書について質問してください...'),
      'テスト質問'
    );

    const sendButton = screen.getByText('送信').closest('button');
    expect(sendButton).not.toBeDisabled();
  });

  it('queries the backend RAG API and renders sources', async () => {
    const user = userEvent.setup();
    renderWithProviders(<ChatPage />);

    await user.type(
      screen.getByPlaceholderText('文書について質問してください...'),
      '品質管理について教えて'
    );
    await user.click(screen.getByText('送信'));

    await waitFor(() => {
      expect(screen.getAllByText(/製品Aの不良率/).length).toBeGreaterThan(0);
    });
    expect(screen.getAllByText(/品質管理月次レポート/).length).toBeGreaterThan(0);
    expect(screen.queryByText(/Phase2 Backend未実装/)).not.toBeInTheDocument();
  });
});
