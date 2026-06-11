import React from 'react';

/* ──────────────────────────────────────────────────────────────────────────
   Empty-state hero — premium, restrained. Static CSS gradients only
   (the old canvas starfield is intentionally retired: zero rAF cost).
   ────────────────────────────────────────────────────────────────────────── */

const SUGGESTED_PROMPTS = [
  'How is Bitcoin doing today?',
  'Why did AAPL move this week?',
  'Is ETH risky right now?',
  "What's the macro picture for EUR/USD?",
];

const CAPABILITIES = [
  { title: 'Live market data', detail: 'Price, RSI, volume from real feeds' },
  { title: 'FinBERT sentiment', detail: 'News & social, scored by AI' },
  { title: 'Macro coverage', detail: 'Central banks across 80 countries' },
  { title: 'Evidence-first', detail: 'Every number carries its source' },
];

export default function HeroState({ onPrompt, quota, isAuthenticated, sending }) {
  const remaining = quota?.remaining;
  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col items-center px-4 pb-16 pt-20 text-center sm:pt-28">
      <div className="rounded-full border border-white/10 bg-white/[0.03] px-3 py-1 text-[11px] uppercase tracking-[0.2em] text-slate-400">
        SafeCapitAI · Market Copilot
      </div>
      <h1 className="mt-6 text-4xl font-semibold leading-tight tracking-tight text-white sm:text-5xl">
        Ask the market.
        <br />
        <span className="bg-gradient-to-r from-cyan-300 to-indigo-300 bg-clip-text text-transparent">
          Get evidence, not opinions.
        </span>
      </h1>
      <p className="mt-4 max-w-md text-sm leading-relaxed text-slate-400">
        One question fans out across live prices, FinBERT news & social sentiment, whale
        activity and central-bank signals — assembled into a sourced answer.
      </p>

      <div className="mt-8 flex w-full flex-wrap justify-center gap-2">
        {SUGGESTED_PROMPTS.map((prompt) => (
          <button
            key={prompt}
            type="button"
            disabled={sending}
            onClick={() => onPrompt(prompt)}
            className="rounded-full border border-white/10 bg-white/[0.03] px-4 py-2 text-xs text-slate-300 transition-colors hover:border-cyan-400/40 hover:bg-cyan-500/[0.06] hover:text-cyan-200 disabled:opacity-50"
          >
            {prompt}
          </button>
        ))}
      </div>

      {!isAuthenticated && typeof remaining === 'number' && (
        <p className="mt-6 text-xs text-slate-500">
          {remaining > 0
            ? `${remaining} free question${remaining === 1 ? '' : 's'} left — sign in for unlimited access.`
            : 'Free preview used — sign in for unlimited questions.'}
        </p>
      )}

      <div className="mt-14 grid w-full grid-cols-2 gap-3 sm:grid-cols-4">
        {CAPABILITIES.map((cap) => (
          <div key={cap.title} className="rounded-2xl border border-white/10 bg-white/[0.02] p-4 text-left">
            <div className="text-xs font-medium text-white">{cap.title}</div>
            <div className="mt-1 text-[11px] leading-relaxed text-slate-500">{cap.detail}</div>
          </div>
        ))}
      </div>

      <p className="mt-10 text-[11px] text-slate-600">
        Data summaries only — SafeCapitAI does not provide buy or sell advice.
      </p>
    </div>
  );
}
