import Markdown from 'react-markdown';
import rehypeSanitize from 'rehype-sanitize';
import { User, Bot } from 'lucide-react';
import type { ChatMessage as ChatMessageType } from '../../types/rag';
import { LoadingSpinner } from '../common/LoadingSpinner';

interface ChatMessageProps {
  message: ChatMessageType;
}

export function ChatMessage({ message }: ChatMessageProps) {
  const isUser = message.role === 'user';

  return (
    <div className={`flex gap-3 ${isUser ? 'justify-end' : ''}`}>
      {!isUser && (
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-500/20">
          <Bot className="h-4 w-4 text-indigo-400" />
        </div>
      )}

      <div
        className={`max-w-[75%] rounded-xl px-4 py-3 ${
          isUser
            ? 'bg-indigo-600 text-white'
            : 'border border-slate-700 bg-slate-900 text-slate-200'
        }`}
      >
        {message.isLoading ? (
          <div className="flex items-center gap-2 py-1">
            <LoadingSpinner size="sm" />
            <span className="text-sm text-slate-400">回答を生成中...</span>
          </div>
        ) : message.isError ? (
          <p className="text-sm text-red-300">回答の生成に失敗しました。</p>
        ) : isUser ? (
          <p className="text-sm">{message.content}</p>
        ) : (
          <div className="prose prose-sm prose-invert max-w-none">
            <Markdown rehypePlugins={[rehypeSanitize]}>{message.content}</Markdown>
          </div>
        )}
      </div>

      {isUser && (
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-700">
          <User className="h-4 w-4 text-slate-300" />
        </div>
      )}
    </div>
  );
}
