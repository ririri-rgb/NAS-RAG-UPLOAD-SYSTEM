import { useState, useRef, useEffect } from 'react';
import { Send } from 'lucide-react';
import { PageHeader } from '../components/common/PageHeader';
import { ChatMessage } from '../components/chat/ChatMessage';
import { SourceList } from '../components/chat/SourceList';
import { useRAGMutation } from '../hooks/useRAG';
import type { ChatMessage as ChatMessageType } from '../types/rag';

export function ChatPage() {
  const [messages, setMessages] = useState<ChatMessageType[]>([]);
  const [input, setInput] = useState('');
  const ragMutation = useRAGMutation();
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const question = input.trim();
    if (!question || ragMutation.isPending) return;

    const userMessage: ChatMessageType = {
      id: crypto.randomUUID(),
      role: 'user',
      content: question,
      timestamp: new Date(),
    };

    const loadingMessage: ChatMessageType = {
      id: crypto.randomUUID(),
      role: 'assistant',
      content: '',
      timestamp: new Date(),
      isLoading: true,
    };

    setMessages((prev) => [...prev, userMessage, loadingMessage]);
    setInput('');

    ragMutation.mutate(
      { question },
      {
        onSuccess: (data) => {
          setMessages((prev) => {
            const updated = prev.filter((m) => !m.isLoading);
            const assistantMessage: ChatMessageType = {
              id: crypto.randomUUID(),
              role: 'assistant',
              content: data.answer,
              sources: data.sources,
              timestamp: new Date(),
            };
            return [...updated, assistantMessage];
          });
        },
        onError: () => {
          setMessages((prev) => {
            const updated = prev.filter((m) => !m.isLoading);
            const errorMessage: ChatMessageType = {
              id: crypto.randomUUID(),
              role: 'assistant',
              content: '',
              timestamp: new Date(),
              isError: true,
            };
            return [...updated, errorMessage];
          });
        },
      }
    );
  };

  return (
    <div className="flex h-full flex-col">
      <PageHeader title="RAGチャット" description="文書ベースのAI質問応答" />

      {/* Messages area */}
      <div className="flex-1 space-y-4 overflow-y-auto pb-4">
        {messages.length === 0 && (
          <div className="flex flex-col items-center justify-center py-16">
            <p className="text-sm text-slate-500">質問を入力してください</p>
          </div>
        )}
        {messages.map((msg) => (
          <div key={msg.id} className="space-y-2">
            <ChatMessage message={msg} />
            {msg.sources && msg.sources.length > 0 && (
              <div className="ml-11">
                <SourceList sources={msg.sources} />
              </div>
            )}
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      {/* Input area */}
      <form
        onSubmit={handleSubmit}
        className="flex gap-3 border-t border-slate-800 pt-4"
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="文書について質問してください..."
          className="flex-1 rounded-xl border border-slate-700 bg-slate-900 px-4 py-3 text-sm text-slate-200 placeholder-slate-500 outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-500/30"
        />
        <button
          type="submit"
          disabled={!input.trim() || ragMutation.isPending}
          className="flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-medium text-white transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Send className="h-4 w-4" />
          送信
        </button>
      </form>
    </div>
  );
}
