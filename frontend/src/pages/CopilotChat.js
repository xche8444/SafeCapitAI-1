import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { apiService } from '../services/api';
import useChatSession from '../hooks/useChatSession';
import HeroState from '../components/chat/HeroState';
import TurnMessage from '../components/chat/TurnMessage';
import PriceChart from '../components/chat/PriceChart';

/* ──────────────────────────────────────────────────────────────────────────
   Market Copilot — the unified AI chat page (routes "/", "/chat").
   Sign-in only: anonymous users get an instant login wall (no API call);
   authenticated users are unlimited. Honest loading, zero fake delays.
   ────────────────────────────────────────────────────────────────────────── */

const MODULE_SHORTCUTS = [
  { label: 'Dashboard', route: '/dashboard' },
  // Message Intelligence temporarily hidden from the UI (route/code kept)
  // { label: 'Message Intelligence', route: '/message-intel' },
  { label: 'Market Shake', route: '/analysis/market-shake' },
  { label: 'Government Macro', route: '/government' },
  { label: 'Portfolio', route: '/portfolio-neo' },
  { label: 'Calendar', route: '/calendar' },
];

const PRICE_POLL_MS = 30_000;

function ContextRail({ onNewChat, hasMessages }) {
  const navigate = useNavigate();
  return (
    <aside className="sticky top-24 hidden h-fit w-full flex-col gap-4 xl:flex">
      <button
        type="button"
        onClick={onNewChat}
        disabled={!hasMessages}
        className="w-full rounded-xl border border-white/10 bg-white/[0.03] px-4 py-2.5 text-left text-sm font-medium text-white transition-colors hover:border-cyan-400/40 disabled:opacity-40"
      >
        + New conversation
      </button>
      <div className="rounded-2xl border border-white/10 bg-white/[0.02] p-4">
        <div className="text-[11px] font-medium uppercase tracking-wider text-slate-500">Workspaces</div>
        <div className="mt-3 space-y-1">
          {MODULE_SHORTCUTS.map((item) => (
            <button
              key={item.route}
              type="button"
              onClick={() => navigate(item.route)}
              className="block w-full rounded-lg px-2 py-1.5 text-left text-sm text-slate-400 transition-colors hover:bg-white/[0.04] hover:text-cyan-200"
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>
    </aside>
  );
}

function EvidenceRail({ activeAsset, livePrice, latestTurn }) {
  if (!activeAsset?.symbol) return <aside className="hidden xl:block" />;
  // Prefer the live 30s-poll data; fall back to the latest turn's price block.
  const priceBlock = (latestTurn?.evidence || []).find(
    (b) => b.type === 'price_tape' || b.id === 'price' || String(b.id).endsWith(':price')
  );
  const data = livePrice?.data || priceBlock?.data || null;
  const asOf = livePrice?.asOf || priceBlock?.as_of || null;
  return (
    <aside className="sticky top-24 hidden h-fit w-full flex-col gap-4 xl:flex">
      <PriceChart asset={activeAsset} data={data} asOf={asOf} />
    </aside>
  );
}

function Composer({ onSend, sending, disabled, quota, isAuthenticated }) {
  const [value, setValue] = useState('');
  const inputRef = useRef(null);

  const submit = (event) => {
    event.preventDefault();
    if (!value.trim() || sending || disabled) return;
    onSend(value);
    setValue('');
  };

  return (
    <form onSubmit={submit} className="relative">
      <input
        ref={inputRef}
        value={value}
        onChange={(event) => setValue(event.target.value)}
        disabled={disabled}
        placeholder={disabled ? 'Sign in to keep asking…' : 'Ask about any asset or the market…'}
        className="w-full rounded-2xl border border-white/10 bg-white/[0.04] py-3.5 pl-5 pr-24 text-sm text-white placeholder-slate-500 outline-none backdrop-blur-md transition-colors focus:border-cyan-400/50 disabled:opacity-50"
        aria-label="Ask the Market Copilot"
      />
      <div className="absolute inset-y-0 right-2 flex items-center gap-2">
        {!isAuthenticated && !disabled && (
          <span className="hidden rounded-full border border-white/10 px-2 py-0.5 text-[10px] text-slate-500 sm:inline">
            sign in to chat
          </span>
        )}
        <button
          type="submit"
          disabled={sending || disabled || !value.trim()}
          className="rounded-xl bg-cyan-500 px-4 py-2 text-sm font-semibold text-[#02040a] transition-colors hover:bg-cyan-400 disabled:opacity-40"
        >
          {sending ? '…' : 'Ask'}
        </button>
      </div>
    </form>
  );
}

export default function CopilotChat() {
  const navigate = useNavigate();
  const { user, loading: authLoading } = useAuth();
  const isAuthenticated = Boolean(user);
  const {
    messages,
    activeAsset,
    quota,
    sending,
    limitReached,
    send,
    chooseAsset,
    pushLoginWall,
    patchLatestPriceCard,
    clear,
  } = useChatSession();

  // Show the local login wall ONLY when we're certain the visitor is anonymous
  // (auth finished restoring and there's no user). While auth is still loading,
  // send normally — chatService reads the token from localStorage, so a
  // logged-in user is authenticated by the backend even mid-restore.
  const submitMessage = useCallback(
    (text) => {
      if (!isAuthenticated && !authLoading) {
        pushLoginWall(text);
        return undefined;
      }
      return send(text);
    },
    [isAuthenticated, authLoading, pushLoginWall, send]
  );

  const threadEndRef = useRef(null);
  const [livePrice, setLivePrice] = useState(null);

  const lastUserPromptBefore = useCallback(
    (assistantId) => {
      const index = messages.findIndex((m) => m.id === assistantId);
      for (let i = index - 1; i >= 0; i -= 1) {
        if (messages[i].role === 'user') return messages[i].content;
      }
      return '';
    },
    [messages]
  );

  const latestAnswer = useMemo(
    () => [...messages].reverse().find((m) => m.role === 'assistant' && m.turn?.kind === 'answer')?.turn,
    [messages]
  );

  // Auto-scroll on new content.
  useEffect(() => {
    threadEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages.length, sending]);

  // Consume a prompt handed off from the guided landing chat (sessionStorage,
  // set by LandingChat_new before navigating here). Key is removed first so
  // this fires at most once.
  useEffect(() => {
    if (authLoading) return;
    const pending = window.sessionStorage.getItem('safecapitai:smart-pending-prompt');
    if (!pending) return;
    window.sessionStorage.removeItem('safecapitai:smart-pending-prompt');
    submitMessage(pending);
  }, [authLoading, submitMessage]);

  // Live price poll for the active asset — only while the tab is visible.
  useEffect(() => {
    if (!activeAsset?.symbol) {
      setLivePrice(null);
      return undefined;
    }
    let cancelled = false;

    const poll = async () => {
      if (document.visibilityState !== 'visible') return;
      try {
        const result = await apiService.getMarketSummaryWithIndicators(
          activeAsset.symbol.replace('/', ''),
          activeAsset.market === 'stocks' ? 'stock' : activeAsset.market,
          90
        );
        if (cancelled || !result?.success) return;
        const data = result.data || result;
        setLivePrice({ data, asOf: new Date().toISOString() });
        if (latestAnswer?.turn_id) patchLatestPriceCard(latestAnswer.turn_id, data);
      } catch {
        /* polling is best-effort */
      }
    };

    poll();
    const timer = window.setInterval(poll, PRICE_POLL_MS);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [activeAsset?.symbol, activeAsset?.market, latestAnswer?.turn_id, patchLatestPriceCard]);

  const handleRetryBlock = useCallback(
    async (block) => {
      if (block.id === 'price' && activeAsset?.symbol) {
        try {
          const result = await apiService.getMarketSummaryWithIndicators(
            activeAsset.symbol.replace('/', ''),
            activeAsset.market === 'stocks' ? 'stock' : activeAsset.market,
            90
          );
          if (result?.success && latestAnswer?.turn_id) {
            patchLatestPriceCard(latestAnswer.turn_id, result.data || result);
          }
          return;
        } catch {
          /* fall through to module link */
        }
      }
      const route = block.source?.module_route;
      if (route) navigate(route);
    },
    [activeAsset, latestAnswer?.turn_id, patchLatestPriceCard, navigate]
  );

  const composerDisabled = !isAuthenticated && limitReached;
  const hasMessages = messages.length > 0;

  return (
    <div className="relative min-h-screen w-full bg-[#02040a] text-white">
      {/* Static atmosphere — two radial gradients, zero animation cost. */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            'radial-gradient(ellipse 60% 40% at 15% 0%, rgba(34,211,238,0.06), transparent 60%),' +
            'radial-gradient(ellipse 50% 40% at 90% 90%, rgba(99,102,241,0.05), transparent 60%)',
        }}
      />

      <div className="relative mx-auto grid w-full max-w-7xl grid-cols-1 gap-6 px-4 pb-36 pt-24 xl:grid-cols-[240px_minmax(0,1fr)_280px]">
        <ContextRail onNewChat={clear} hasMessages={hasMessages} />

        <main className="mx-auto w-full max-w-3xl">
          {!hasMessages ? (
            <HeroState onPrompt={submitMessage} quota={quota} isAuthenticated={isAuthenticated} sending={sending} />
          ) : (
            <div className="space-y-6 pt-4">
              {messages.map((message) =>
                message.role === 'user' ? (
                  <div key={message.id} className="flex justify-end">
                    <div className="max-w-[85%] rounded-2xl rounded-br-md border border-cyan-400/20 bg-cyan-500/[0.08] px-4 py-2.5 text-sm text-white">
                      {message.content}
                    </div>
                  </div>
                ) : (
                  <TurnMessage
                    key={message.id}
                    message={message}
                    sending={sending}
                    onChoose={chooseAsset}
                    onFollowUp={submitMessage}
                    onRetryBlock={handleRetryBlock}
                    originalPrompt={lastUserPromptBefore(message.id)}
                  />
                )
              )}
              <div ref={threadEndRef} />
            </div>
          )}
        </main>

        <EvidenceRail activeAsset={activeAsset} livePrice={livePrice} latestTurn={latestAnswer} />
      </div>

      {/* Sticky composer */}
      <div className="fixed inset-x-0 bottom-0 z-20 border-t border-white/5 bg-[#02040a]/85 backdrop-blur-md">
        <div className="mx-auto w-full max-w-3xl px-4 py-4">
          <Composer
            onSend={submitMessage}
            sending={sending}
            disabled={composerDisabled}
            quota={quota}
            isAuthenticated={isAuthenticated}
          />
          <p className="mt-2 text-center text-[10px] text-slate-600">
            Evidence-based data summaries · not investment advice
          </p>
        </div>
      </div>
    </div>
  );
}
