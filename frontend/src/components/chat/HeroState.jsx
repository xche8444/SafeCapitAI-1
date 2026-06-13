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
      <style>{`
        @keyframes metallicSheen { to { background-position: 200% center; } }
        .metallic-headline {
          background-image: linear-gradient(
            100deg,
            #6b7688 0%, #ffffff 18%, #c7d0dc 33%, #f4f8fc 50%,
            #aab6c6 64%, #ffffff 80%, #7c8799 100%
          );
          background-size: 200% auto;
          -webkit-background-clip: text; background-clip: text;
          color: transparent; -webkit-text-fill-color: transparent;
          animation: metallicSheen 7s linear infinite;
          filter: drop-shadow(0 1px 1px rgba(0,0,0,0.5));
        }
        .metallic-headline--accent {
          background-image: linear-gradient(
            100deg,
            #0e7490 0%, #a5f3fc 20%, #67e8f9 38%, #e0f2fe 52%,
            #818cf8 66%, #c7d2fe 82%, #4f46e5 100%
          );
          background-size: 200% auto;
        }
        @media (prefers-reduced-motion: reduce) {
          .metallic-headline { animation: none; }
        }
      `}</style>
      <h1 className="mt-6 text-4xl font-semibold leading-tight tracking-tight sm:text-5xl">
        <span className="metallic-headline">Ask the market.</span>
        <br />
        <span className="metallic-headline metallic-headline--accent">Get evidence, not opinions.</span>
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

      {!isAuthenticated && (
        <p className="mt-6 text-xs text-slate-500">
          Sign in to start — the copilot is free with an account (unlimited questions).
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
