import React from 'react';
import { Landmark, MessageSquare, Newspaper, Sparkles } from 'lucide-react';
import { buildMessageIntelligenceActions, normalizeLandingAsset } from './landingChatRouting';

const ICONS = {
  news: Newspaper,
  social: MessageSquare,
  government: Landmark,
};

export default function MessageIntelligenceShortcutCard({
  asset,
  title = 'Go deeper with Message Intelligence',
  body = 'Choose which message stream you want to open for this asset.',
  onNavigate,
}) {
  const normalizedAsset = normalizeLandingAsset(asset);
  const actions = buildMessageIntelligenceActions(normalizedAsset);

  if (!normalizedAsset?.ticker || typeof onNavigate !== 'function') return null;

  return (
    <div className="w-full rounded-[28px] border border-cyan-400/20 bg-gradient-to-br from-[#091325] via-[#0e1e3c] to-[#09111d] p-5 shadow-[0_24px_60px_rgba(5,12,24,0.55)]">
      <div className="flex items-start gap-3">
        <div className="mt-0.5 flex h-10 w-10 items-center justify-center rounded-2xl bg-cyan-400/10 text-cyan-200">
          <Sparkles className="h-5 w-5" />
        </div>
        <div className="min-w-0">
          <div className="text-sm font-semibold uppercase tracking-[0.18em] text-cyan-200/80">Next best step</div>
          <div className="mt-1 text-xl font-semibold text-white">{title}</div>
          <div className="mt-2 text-sm leading-6 text-white/70">
            {body} <span className="font-semibold text-white">{normalizedAsset.name}</span>.
          </div>
        </div>
      </div>

      <div className="mt-5 grid gap-3 md:grid-cols-3">
        {actions.map((action) => {
          const Icon = ICONS[action.key] || Sparkles;
          return (
            <button
              key={action.key}
              type="button"
              onClick={() => onNavigate(action.path)}
              className="rounded-2xl border border-white/10 bg-white/[0.04] p-4 text-left transition hover:border-cyan-300/40 hover:bg-white/[0.08]"
            >
              <div className="flex items-center gap-2 text-white">
                <Icon className="h-4 w-4 text-cyan-200" />
                <span className="text-sm font-semibold">{action.label}</span>
              </div>
              <div className="mt-2 text-xs leading-5 text-white/60">{action.description}</div>
            </button>
          );
        })}
      </div>
    </div>
  );
}

