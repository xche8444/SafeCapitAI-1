import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { apiService } from '../services/api';
import useChatSession from '../hooks/useChatSession';
import HeroState from '../components/chat/HeroState';
import TurnMessage from '../components/chat/TurnMessage';
import { relativeTime } from '../components/chat/EvidenceCard';

/* ──────────────────────────────────────────────────────────────────────────
   Market Copilot — the unified AI chat page (routes "/", "/chat").
   Anonymous: 3 real questions, then login wall. Authenticated: unlimited.
   Honest loading (skeletons = real pending sources), zero fake delays.
   ────────────────────────────────────────────────────────────────────────── */

const MODULE_SHORTCUTS = [
  { label: 'Dashboard', route: '/dashboard' },
  { label: 'Message Intelligence', route: '/message-intel' },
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
  const evidence = latestTurn?.evidence || [];
  const price = livePrice?.data?.price ?? livePrice?.data?.current_price ?? livePrice?.data?.last_price;
  const change = livePrice?.data?.change_24h_percent ?? livePrice?.data?.percent_change ?? livePrice?.data?.change_24h;
  const changeNum = typeof change === 'string' ? parseFloat(change) : change;
  return (
    <aside className="sticky top-24 hidden h-fit w-full flex-col gap-4 xl:flex">
      {activeAsset && (
        <div className="rounded-2xl border border-cyan-400/20 bg-cyan-500/[0.04] p-4">
          <div className="text-[11px] font-medium uppercase tracking-wider text-slate-500">Watching</div>
          <div className="mt-2 text-lg font-semibold text-white">{activeAsset.symbol}</div>
          <div className="text-xs text-slate-400">
            {activeAsset.name} · <span className="capitalize">{activeAsset.market}</span>
          </div>
          {Number.isFinite(parseFloat(price)) && (
            <div className="mt-3 flex items-baseline gap-2 tabular-nums">
              <span className="text-xl font-semibold text-white">
                ${parseFloat(price).toLocaleString('en-US', { maximumFractionDigits: 2 })}
              </span>
              {Number.isFinite(changeNum) && (
                <span className={`text-xs font-medium ${changeNum > 0 ? 'text-emerald-400' : changeNum < 0 ? 'text-rose-400' : 'text-slate-400'}`}>
                  {changeNum > 0 ? '+' : ''}
                  {changeNum.toFixed(2)}%
                </span>
              )}
            </div>
          )}
          {livePrice?.asOf && (
            <div className="mt-1 text-[11px] text-slate-500" title={livePrice.asOf}>
              live · {relativeTime(livePrice.asOf)} · refreshes 30s
            </div>
          )}
        </div>
      )}
      {evidence.length > 0 && (
        <div className="rounded-2xl border border-white/10 bg-white/[0.02] p-4">
          <div className="text-[11px] font-medium uppercase tracking-wider text-slate-500">Source health</div>
          <ul className="mt-3 space-y-1.5">
            {evidence.map((block) => (
              <li key={block.id} className="flex items-center justify-between text-xs">
                <span className="text-slate-400">{block.source?.label || block.id}</span>
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    block.status === 'ok' ? 'bg-emerald-400' : block.status === 'empty' ? 'bg-slate-500' : 'bg-rose-400'
                  }`}
                  title={block.status}
                />
              </li>
            ))}
          </ul>
        </div>
      )}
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
        {!isAuthenticated && typeof quota?.remaining === 'number' && !disabled && (
          <span className="hidden rounded-full border border-white/10 px-2 py-0.5 text-[10px] text-slate-500 sm:inline tabular-nums">
            {quota.remaining} free left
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
  const { user } = useAuth();
  const isAuthenticated = Boolean(user);
  const {
    messages,
    activeAsset,
    quota,
    sending,
    limitReached,
    send,
    chooseAsset,
    patchLatestPriceCard,
    clear,
  } = useChatSession();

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
          12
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
            12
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
            <HeroState onPrompt={send} quota={quota} isAuthenticated={isAuthenticated} sending={sending} />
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
                    onFollowUp={send}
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
            onSend={send}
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
