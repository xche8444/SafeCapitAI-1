import { useTranslation } from 'react-i18next';

/**
 * Trend Indicator (technical-analysis plan task 1-c).
 * A single, prominent headline that conveys overall market direction "at a
 * glance". Five possible states: Bullish, Bearish, Sideways, Reversal Risk,
 * High Volatility.
 */

export type TrendIndicatorState =
  | 'Bullish'
  | 'Bearish'
  | 'Sideways'
  | 'Reversal Risk'
  | 'High Volatility'
  | 'No Data';

interface TrendIndicatorBannerProps {
  isDark: boolean;
  state: TrendIndicatorState | string;
  confidence?: string | null;
  reason?: string | null;
}

interface StateStyle {
  glyph: string;
  dark: string;
  light: string;
  chipDark: string;
  chipLight: string;
}

const STATE_STYLES: Record<string, StateStyle> = {
  Bullish: {
    glyph: '▲',
    dark: 'border-emerald-400/30 bg-emerald-400/10 text-emerald-300',
    light: 'border-emerald-300 bg-emerald-50 text-emerald-700',
    chipDark: 'bg-emerald-400/15 text-emerald-200',
    chipLight: 'bg-emerald-100 text-emerald-700',
  },
  Bearish: {
    glyph: '▼',
    dark: 'border-red-400/30 bg-red-400/10 text-red-300',
    light: 'border-red-300 bg-red-50 text-red-700',
    chipDark: 'bg-red-400/15 text-red-200',
    chipLight: 'bg-red-100 text-red-700',
  },
  Sideways: {
    glyph: '↔',
    dark: 'border-slate-400/30 bg-slate-400/10 text-slate-300',
    light: 'border-slate-300 bg-slate-50 text-slate-600',
    chipDark: 'bg-slate-400/15 text-slate-200',
    chipLight: 'bg-slate-100 text-slate-600',
  },
  'Reversal Risk': {
    glyph: '⟳',
    dark: 'border-amber-400/30 bg-amber-400/10 text-amber-300',
    light: 'border-amber-300 bg-amber-50 text-amber-700',
    chipDark: 'bg-amber-400/15 text-amber-200',
    chipLight: 'bg-amber-100 text-amber-700',
  },
  'High Volatility': {
    glyph: '⚡',
    dark: 'border-fuchsia-400/30 bg-fuchsia-400/10 text-fuchsia-300',
    light: 'border-fuchsia-300 bg-fuchsia-50 text-fuchsia-700',
    chipDark: 'bg-fuchsia-400/15 text-fuchsia-200',
    chipLight: 'bg-fuchsia-100 text-fuchsia-700',
  },
  'No Data': {
    glyph: '•',
    dark: 'border-slate-500/30 bg-slate-500/10 text-slate-400',
    light: 'border-slate-200 bg-slate-50 text-slate-400',
    chipDark: 'bg-slate-500/15 text-slate-300',
    chipLight: 'bg-slate-100 text-slate-500',
  },
};

const TrendIndicatorBanner = ({ isDark, state, confidence, reason }: TrendIndicatorBannerProps) => {
  const { t } = useTranslation();
  const style = STATE_STYLES[state] ?? STATE_STYLES['Sideways'];
  const toneClass = isDark ? style.dark : style.light;
  const chipClass = isDark ? style.chipDark : style.chipLight;

  return (
    <div
      className={`flex items-center gap-4 rounded-2xl border px-5 py-4 mb-6 ${toneClass}`}
      role="status"
      aria-label={`Trend indicator: ${state}`}
    >
      <span className="text-3xl leading-none" aria-hidden="true">
        {style.glyph}
      </span>

      <div className="min-w-0 flex-1">
        <div className={`text-[10px] font-bold uppercase tracking-[0.18em] ${isDark ? 'text-gray-400' : 'text-gray-500'}`}>
          {t('Trend Indicator')}
        </div>
        <div className="mt-0.5 flex items-center gap-2.5">
          <span className="text-2xl font-black leading-tight">{t(state)}</span>
          {confidence && (
            <span className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${chipClass}`}>
              {t(confidence)}
            </span>
          )}
        </div>
        {reason && (
          <div className={`mt-1 truncate text-xs ${isDark ? 'text-gray-400' : 'text-gray-500'}`}>
            {reason}
          </div>
        )}
      </div>
    </div>
  );
};

export default TrendIndicatorBanner;
