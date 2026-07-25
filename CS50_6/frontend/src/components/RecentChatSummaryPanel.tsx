import { useEffect, useState } from 'react';

const RECENT_CHATS_KEY = 'safecapitai:recent-chats:v1';
const CURRENT_CHAT_KEY = 'safecapitai:copilot-chat:v1';

interface RecentChat {
  id: string;
  title: string;
  summary: string;
  updatedAt: string;
  messages?: any[];
  activeAsset?: {
    symbol?: string;
    name?: string;
    market?: string;
  } | null;
}

interface RecentChatSummaryPanelProps {
  isDark?: boolean;
}

const loadRecentChats = (): RecentChat[] => {
  try {
    const raw = window.localStorage.getItem(RECENT_CHATS_KEY);
    if (!raw) return [];

    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.slice(0, 5) : [];
  } catch {
    return [];
  }
};

const formatTime = (value: string) => {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return '';

  return date.toLocaleDateString([], {
    month: 'short',
    day: 'numeric',
  });
};

export default function RecentChatSummaryPanel({
  isDark = true,
}: RecentChatSummaryPanelProps) {
  const [chats, setChats] = useState<RecentChat[]>(() => loadRecentChats());

  useEffect(() => {
    const refresh = () => setChats(loadRecentChats());

    window.addEventListener('storage', refresh);
    window.addEventListener('safecapitai:recent-chats-updated', refresh);

    return () => {
      window.removeEventListener('storage', refresh);
      window.removeEventListener('safecapitai:recent-chats-updated', refresh);
    };
  }, []);

  const openChat = (chat: RecentChat) => {
    if (!Array.isArray(chat.messages) || chat.messages.length === 0) {
      console.warn('This chat does not contain restorable messages.');
      return;
    }

    window.localStorage.setItem(
      CURRENT_CHAT_KEY,
      JSON.stringify({
        version: 1,
        savedAt: new Date().toISOString(),
        chatId: chat.id,
        messages: chat.messages,
        activeAsset: chat.activeAsset || null,
      })
    );

    window.location.href = '/chat';
  };

  return (
    <section
      className={`overflow-hidden rounded-2xl border ${
        isDark
          ? 'border-slate-700/70 bg-[#171c35] text-white'
          : 'border-slate-200 bg-white text-slate-900'
      }`}
    >
      <div className="flex items-center justify-between border-b border-slate-700/50 px-5 py-4">
        <div>
          <h2 className="text-lg font-semibold">Recent Chats</h2>
          <p className="mt-1 text-xs text-slate-400">
            Open one of your latest conversations
          </p>
        </div>

        <span className="rounded-md bg-blue-500/10 px-2 py-1 text-[10px] font-semibold text-blue-300">
          {chats.length}/5
        </span>
      </div>

      {!chats.length ? (
        <div className="px-5 py-8 text-center">
          <p className="text-sm text-slate-400">No recent chats yet.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 divide-y divide-slate-700/40 md:grid-cols-2 md:divide-x md:divide-y-0 xl:grid-cols-5">
          {chats.map((chat, index) => {
            const canRestore =
              Array.isArray(chat.messages) && chat.messages.length > 0;

            return (
              <button
                key={chat.id}
                type="button"
                onClick={() => openChat(chat)}
                disabled={!canRestore}
                className={`min-w-0 px-4 py-4 text-left transition ${
                  isDark
                    ? 'hover:bg-white/[0.03]'
                    : 'hover:bg-slate-50'
                } ${
                  canRestore
                    ? 'cursor-pointer'
                    : 'cursor-not-allowed opacity-60'
                }`}
              >
                <div className="mb-3 flex items-center justify-between gap-2">
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-blue-500/10 text-[10px] font-semibold text-blue-300">
                    {index + 1}
                  </span>

                  <span className="text-[10px] text-slate-500">
                    {formatTime(chat.updatedAt)}
                  </span>
                </div>

                <div className="flex items-center gap-2">
                  <h3 className="truncate text-sm font-semibold">
                    {chat.title || `Conversation ${index + 1}`}
                  </h3>

                  {chat.activeAsset?.symbol && (
                    <span className="shrink-0 rounded bg-slate-700/60 px-1.5 py-0.5 text-[9px] font-semibold text-slate-300">
                      {chat.activeAsset.symbol}
                    </span>
                  )}
                </div>

                <p className="mt-2 line-clamp-2 min-h-[40px] text-xs leading-5 text-slate-500">
                  {chat.summary || 'No summary available.'}
                </p>

                <p className="mt-3 text-[10px] font-medium text-blue-300">
                  {canRestore ? 'Open conversation →' : 'Unavailable'}
                </p>
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
}