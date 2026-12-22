import { useState, useRef, useEffect, useMemo } from 'react';
import { Search, Trash2 } from 'lucide-react';
import { useAppStore } from '../lib/store';

interface ConversationEntry {
  id: string;
  title: string;
  model: string;
  updatedAt: number;
  messageCount: number;
}

function formatTimeAgo(ts: number): string {
  const now = Date.now();
  const diffMs = now - ts;
  const diffMinutes = Math.floor(diffMs / 60000);
  const diffHours = Math.floor(diffMs / 3600000);
  const diffDays = Math.floor(diffMs / 86400000);

  if (diffDays > 0) {
    return `${diffDays}d ago`;
  }
  if (diffHours > 0) {
    return `${diffHours}h ago`;
  }
  if (diffMinutes > 0) {
    return `${diffMinutes}m ago`;
  }
  return 'Just now';
}

export function ConversationHistoryPage() {
  const conversations = useAppStore((s) => s.conversations);
  const clearLogs = useAppStore((s) => s.clearLogs);
  const bottomRef = useRef<HTMLDivElement>(null);
  const [query, setQuery] = useState('');

  const filteredConversations = useMemo(() => {
    if (!query.trim()) return conversations;
    const lowerQuery = query.toLowerCase();
    return conversations.filter(
      (c) =>
        c.title.toLowerCase().includes(lowerQuery) ||
        c.model.toLowerCase().includes(lowerQuery),
    );
  }, [conversations, query]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [filteredConversations.length]);

  const handleCopy = async () => {
    const text = filteredConversations
      .map((c) => `${c.title} — ${c.model} — ${c.messages.length} messages — updated ${formatTimeAgo(c.updatedAt)}`)
      .join('\n');
    await navigator.clipboard.writeText(text);
  };

  return (
    <div className="flex-1 flex flex-col overflow-hidden px-6 py-10">
      <div className="max-w-4xl mx-auto w-full flex flex-col flex-1 overflow-hidden">
        <header className="mb-6 shrink-0">
          <div className="flex items-center justify-between gap-3">
            <h1 className="text-lg font-semibold" style={{ color: 'var(--color-text)' }}>
              Conversation History
            </h1>
            <div className="flex items-center gap-2">
              <span className="text-xs" style={{ color: 'var(--color-text-tertiary)' }}>
                {filteredConversations.length} conversations
              </span>
              <button
                onClick={handleCopy}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer"
                style={{ background: 'var(--color-bg-secondary)', color: 'var(--color-text-secondary)', border: '1px solid var(--color-border)' }}
              >
                <Search size={12} /> Copy Summary
              </button>
              <button
                onClick={clearLogs}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer"
                style={{ background: 'var(--color-bg-secondary)', color: 'var(--color-text-secondary)', border: '1px solid var(--color-border)' }}
              >
                <Trash2 size={12} /> Clear All
              </button>
            </div>
          </div>
          <p className="text-sm mt-2 max-w-2xl" style={{ color: 'var(--color-text-secondary)' }}>
            Browse and manage your stored conversations. Use the search above to filter.
          </p>
        </header>

        {/* Search bar */}
        <div className="mb-6">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-xs text-[var(--color-text-tertiary)]" />
            <input
              type="text"
              placeholder="Search conversations..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="pl-8 py-2.5 px-3 rounded-xl outline-none text-sm transition-colors"
              style={{
                background: 'var(--color-bg-secondary)',
                color: 'var(--color-text)',
                border: '1px solid var(--color-border)',
              }}
            />
          </div>
        </div>

        {/* Conversation entries */}
        <div
          className="flex-1 overflow-y-auto rounded-xl p-4 font-mono text-xs leading-relaxed"
          style={{ background: 'var(--color-surface)', border: '1px solid var(--color-border)' }}
        >
          {filteredConversations.length === 0 ? (
            <div className="text-center py-12" style={{ color: 'var(--color-text-tertiary)' }}>
              No conversations yet.
              <p className="mt-2 text-xs" style={{ color: 'var(--color-text-tertiary)' }}>
                Start a new chat or continue existing ones to see them here.
              </p>
            </div>
          ) : (
            filteredConversations.map((entry, i) => (
              <div key={i} className="py-3 flex items-start gap-3 cursor-pointer hover:bg-[var(--color-bg-secondary)] transition-colors rounded-lg">
                <div className="w-8 h-8 rounded-md flex-shrink-0" style={{
                  background: 'var(--color-surface-elevated)',
                  color: 'var(--color-text)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: 12,
                }}>
                  {entry.title.length > 3 ? entry.title.slice(0, 3).toUpperCase() : entry.title}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="text-sm font-medium" style={{ color: 'var(--color-text)' }}>
                    {entry.title}
                  </div>
                  <div className="text-xs text-[var(--color-text-tertiary)]">
                    {entry.messages.length} messages • {formatTimeAgo(entry.updatedAt)} • {entry.model}
                  </div>
                </div>
                <span className="text-xs text-[var(--color-text-tertiary)]">
                  {entry.id.substring(0, 8)}...
                </span>
              </div>
            ))
          )}
          <div ref={bottomRef} />
        </div>
      </div>
    </div>
  );
}