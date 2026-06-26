import { useTranslation } from 'react-i18next';
import type { DeepReportStreamEvent, CommentaryResult } from '../services/api';
import PremiumActionButton from './PremiumActionButton';
import TrendBadge from './TrendBadge';

interface DeepReportDrawerProps {
  isDark: boolean;
  open: boolean;
  ticker: string;
  streaming: boolean;
  events: DeepReportStreamEvent[];
  result: CommentaryResult | null;
  onClose: () => void;
}

const roleTone = (role: string | undefined, isDark: boolean) => {
  if (role === 'bull') {
    return isDark
      ? 'border-emerald-400/25 bg-emerald-500/10 text-emerald-100'
      : 'border-emerald-200 bg-emerald-50 text-emerald-900';
  }
  if (role === 'bear') {
    return isDark
      ? 'border-rose-400/25 bg-rose-500/10 text-rose-100'
      : 'border-rose-200 bg-rose-50 text-rose-900';
  }
  return isDark
    ? 'border-blue-400/25 bg-blue-500/10 text-blue-100'
    : 'border-blue-200 bg-blue-50 text-blue-900';
};

const roleLabel = (role: string | undefined, t: any) => {
  if (role === 'bull') return t('Bull');
  if (role === 'bear') return t('Bear');
  if (role === 'manager') return t('Manager');
  return t('System');
};

const DeepReportDrawer = ({
  isDark,
  open,
  ticker,
  streaming,
  events,
  result,
  onClose,
}: DeepReportDrawerProps) => {
  const { t } = useTranslation();
  const panelBg = isDark ? 'bg-[#101525] border-[#2A3150]' : 'bg-white border-slate-200';
  const textMain = isDark ? 'text-white' : 'text-slate-950';
  const textSub = isDark ? 'text-slate-400' : 'text-slate-500';
  const backdrop = open ? 'pointer-events-auto opacity-100' : 'pointer-events-none opacity-0';
  const slide = open ? 'translate-x-0' : 'translate-x-full';
  const messageEvents = events.filter((event) => event.type === 'message' || event.type === 'final');
  const statusEvents = events.filter((event) => event.type === 'status' || event.type === 'error' || event.type === 'done');

  return (
    <div className={`fixed inset-0 z-50 transition-opacity duration-200 ${backdrop}`}>
      <div className="absolute inset-0 bg-black/35" onClick={onClose} />
      <aside
        className={`absolute right-0 top-0 h-full w-full max-w-[680px] border-l shadow-2xl transition-transform duration-300 ${slide} ${panelBg}`}
      >
        <div className={`flex h-full flex-col ${textMain}`}>
          <div className={`shrink-0 border-b px-5 py-4 ${isDark ? 'border-[#2A3150]' : 'border-slate-200'}`}>
            <div className="flex items-start justify-between gap-4">
              <div>
                <div className={`text-xs font-bold uppercase tracking-widest ${textSub}`}>{t('Deep AI Research Debate')}</div>
                <div className="mt-1 flex items-center gap-3">
                  <h2 className="text-xl font-bold tracking-tight">{ticker}</h2>
                  {result && <TrendBadge text={result.verdict} isDark={isDark} />}
                  {streaming && (
                    <span className={`text-xs ${isDark ? 'text-cyan-300' : 'text-blue-700'}`}>
                      Live
                    </span>
                  )}
                </div>
              </div>
              <PremiumActionButton isDark={isDark} size="sm" onClick={onClose}>
                Close
              </PremiumActionButton>
            </div>
          </div>

          <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4 custom-scrollbar">
            <div className="space-y-3">
              {statusEvents.map((event, index) => (
                <div
                  key={`status-${index}`}
                  className={`rounded-md border px-3 py-2 text-xs ${
                    event.type === 'error'
                      ? isDark
                        ? 'border-amber-500/20 bg-amber-500/10 text-amber-300'
                        : 'border-amber-200 bg-amber-50 text-amber-800'
                      : isDark
                        ? 'border-slate-700 bg-slate-900/60 text-slate-300'
                        : 'border-slate-200 bg-slate-50 text-slate-600'
                  }`}
                >
                  {t(event.message || '')}
                </div>
              ))}

              {messageEvents.map((event, index) => {
                const role = event.type === 'final' ? 'manager' : event.role;
                return (
                  <article key={`message-${index}`} className={`rounded-lg border p-4 ${roleTone(role, isDark)}`}>
                    <div className="mb-2 flex items-center justify-between gap-3">
                      <div className="text-xs font-bold uppercase tracking-widest">{roleLabel(role, t)}</div>
                      <div className="text-xs opacity-70">{t(event.title || '')}</div>
                    </div>
                    <p className="whitespace-pre-wrap text-sm leading-6">{t(event.content || '')}</p>
                  </article>
                );
              })}

              {streaming && (
                <div className={`flex items-center gap-2 py-3 text-sm ${textSub}`}>
                  <svg className="h-4 w-4 animate-spin text-blue-400" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8z" />
                  </svg>
                  {t('Research debate in progress...')}
                </div>
              )}
            </div>
          </div>

          {result && (
            <div className={`shrink-0 border-t px-5 py-4 ${isDark ? 'border-[#2A3150] bg-[#141A2D]' : 'border-slate-200 bg-slate-50'}`}>
              <div className="mb-2 flex items-center justify-between">
                <span className={`text-xs font-bold uppercase tracking-widest ${textSub}`}>{t('Final View')}</span>
                <span className={`text-xs font-semibold ${textSub}`}>{Math.round(result.confidence * 100)}% {t('confidence')}</span>
              </div>
              <p className={`line-clamp-3 text-sm leading-6 ${isDark ? 'text-slate-300' : 'text-slate-700'}`}>
                {t(result.prediction || result.analysis || '')}
              </p>
            </div>
          )}
        </div>
      </aside>
    </div>
  );
};

export default DeepReportDrawer;
