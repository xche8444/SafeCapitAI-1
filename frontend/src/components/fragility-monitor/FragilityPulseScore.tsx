import { useId, type CSSProperties } from 'react'

type FragilityPulseScoreProps = {
  score: number | null | undefined
  maxScore?: number
  confidenceScore?: number | null
  confidenceLevel?: string | null
  leverage?: number | string | null
  currentRatio?: number | string | null
  showLiveIndicator?: boolean
  labels?: {
    confidenceLevel?: string
    leverage?: string
    currentRatio?: string
  }
}

type PulseCssVariables = Record<`--${string}`, string>
type PulseStyle = CSSProperties & PulseCssVariables

const DEFAULT_MAX_SCORE = 100
const RISK_TONES = {
  stable: {
    border: 'border-emerald-200/35',
    title: 'text-emerald-100',
    badge: 'border-emerald-300/25 bg-emerald-400/10 text-emerald-100',
    text: 'text-emerald-200',
    softText: 'text-emerald-100/75',
    metadata: 'text-emerald-50',
    variables: {
      '--fragility-pulse-main': 'rgb(110, 231, 183)',
      '--fragility-pulse-secondary': 'rgb(94, 234, 212)',
      '--fragility-pulse-track': 'rgba(16, 185, 129, 0.24)',
      '--fragility-pulse-track-secondary': 'rgba(20, 184, 166, 0.18)',
      '--fragility-pulse-soft': 'rgba(110, 231, 183, 0.24)',
      '--fragility-pulse-glow': 'rgba(110, 231, 183, 0.78)',
      '--fragility-pulse-bg': 'rgba(6, 78, 59, 0.26)',
      '--fragility-pulse-progress-start': 'rgb(209, 250, 229)',
      '--fragility-pulse-progress-mid': 'rgb(153, 246, 228)',
      '--fragility-pulse-progress-end': 'rgb(103, 232, 249)',
    },
  },
  warning: {
    border: 'border-amber-200/40',
    title: 'text-amber-100',
    badge: 'border-amber-300/25 bg-amber-400/10 text-amber-100',
    text: 'text-amber-100',
    softText: 'text-amber-100/75',
    metadata: 'text-amber-50',
    variables: {
      '--fragility-pulse-main': 'rgb(252, 211, 77)',
      '--fragility-pulse-secondary': 'rgb(251, 191, 36)',
      '--fragility-pulse-track': 'rgba(245, 158, 11, 0.25)',
      '--fragility-pulse-track-secondary': 'rgba(217, 119, 6, 0.2)',
      '--fragility-pulse-soft': 'rgba(252, 211, 77, 0.24)',
      '--fragility-pulse-glow': 'rgba(251, 191, 36, 0.82)',
      '--fragility-pulse-bg': 'rgba(120, 53, 15, 0.25)',
      '--fragility-pulse-progress-start': 'rgb(254, 243, 199)',
      '--fragility-pulse-progress-mid': 'rgb(252, 211, 77)',
      '--fragility-pulse-progress-end': 'rgb(251, 146, 60)',
    },
  },
  fragile: {
    border: 'border-rose-200/40',
    title: 'text-rose-100',
    badge: 'border-rose-300/25 bg-rose-400/10 text-rose-100',
    text: 'text-rose-100',
    softText: 'text-rose-100/75',
    metadata: 'text-rose-50',
    variables: {
      '--fragility-pulse-main': 'rgb(251, 113, 133)',
      '--fragility-pulse-secondary': 'rgb(244, 63, 94)',
      '--fragility-pulse-track': 'rgba(244, 63, 94, 0.25)',
      '--fragility-pulse-track-secondary': 'rgba(225, 29, 72, 0.2)',
      '--fragility-pulse-soft': 'rgba(251, 113, 133, 0.25)',
      '--fragility-pulse-glow': 'rgba(251, 113, 133, 0.86)',
      '--fragility-pulse-bg': 'rgba(136, 19, 55, 0.26)',
      '--fragility-pulse-progress-start': 'rgb(255, 228, 230)',
      '--fragility-pulse-progress-mid': 'rgb(251, 113, 133)',
      '--fragility-pulse-progress-end': 'rgb(244, 63, 94)',
    },
  },
  unknown: {
    border: 'border-cyan-300/25',
    title: 'text-cyan-100',
    badge: 'border-cyan-300/25 bg-cyan-400/10 text-cyan-100',
    text: 'text-emerald-200',
    softText: 'text-cyan-100/75',
    metadata: 'text-cyan-50',
    variables: {
      '--fragility-pulse-main': 'rgb(103, 232, 249)',
      '--fragility-pulse-secondary': 'rgb(94, 234, 212)',
      '--fragility-pulse-track': 'rgba(14, 116, 144, 0.26)',
      '--fragility-pulse-track-secondary': 'rgba(20, 184, 166, 0.2)',
      '--fragility-pulse-soft': 'rgba(103, 232, 249, 0.24)',
      '--fragility-pulse-glow': 'rgba(103, 232, 249, 0.78)',
      '--fragility-pulse-bg': 'rgba(8, 47, 73, 0.24)',
      '--fragility-pulse-progress-start': 'rgb(209, 250, 229)',
      '--fragility-pulse-progress-mid': 'rgb(153, 246, 228)',
      '--fragility-pulse-progress-end': 'rgb(103, 232, 249)',
    },
  },
} as const

type RiskToneKey = keyof typeof RISK_TONES

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value))
}

function toFiniteNumber(value: number | null | undefined): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

function formatScore(value: number | null): string {
  if (value == null) return '--'
  return String(value)
}

function formatConfidence(value: number | null | undefined): string {
  return value == null ? '--' : String(value)
}

function formatRatio(value: number | string | null | undefined): string {
  if (value == null) return '--'
  if (typeof value === 'number') return Number.isFinite(value) ? value.toFixed(2) : '--'
  const trimmed = value.trim()
  return trimmed || '--'
}

function riskToneForScore(scorePercent: number, hasScore: boolean): RiskToneKey {
  if (!hasScore) return 'unknown'
  if (scorePercent >= 70) return 'fragile'
  if (scorePercent >= 40) return 'warning'
  return 'stable'
}

export function FragilityPulseScore({
  score,
  maxScore = DEFAULT_MAX_SCORE,
  confidenceScore,
  confidenceLevel,
  leverage,
  currentRatio,
  showLiveIndicator = true,
  labels,
}: FragilityPulseScoreProps) {
  const glowId = useId().replace(/:/g, '')
  const numericScore = toFiniteNumber(score)
  const safeMaxScore = Number.isFinite(maxScore) && maxScore > 0 ? maxScore : DEFAULT_MAX_SCORE
  const scorePercent = numericScore == null ? 0 : clamp((numericScore / safeMaxScore) * 100, 0, 100)
  const tone = RISK_TONES[riskToneForScore(scorePercent, numericScore != null)]
  const pulseDuration = 5.4 - scorePercent * 0.044
  const pulseStrength = 0.18 + scorePercent * 0.006
  const pulseScale = 1.025 + scorePercent * 0.0012
  const pulseStyle: PulseStyle = {
    ...tone.variables,
    '--fragility-pulse-duration': `${pulseDuration.toFixed(2)}s`,
    '--fragility-pulse-halo-duration': `${(pulseDuration + 0.2).toFixed(2)}s`,
    '--fragility-pulse-strength': `${Math.min(0.86, pulseStrength).toFixed(2)}`,
    '--fragility-pulse-scale': pulseScale.toFixed(3),
    '--fragility-pulse-progress-width': `${Math.max(4, scorePercent)}%`,
  }

  const outerRadius = 96
  const outerCircumference = 2 * Math.PI * outerRadius
  const outerArc = (scorePercent / 100) * outerCircumference
  const minimumVisibleArc = 3
  const scoreArcLength = scorePercent > 0 ? Math.max(minimumVisibleArc, outerArc) : 0

  const metadataLabels = {
    confidenceLevel: labels?.confidenceLevel ?? 'Confidence level',
    leverage: labels?.leverage ?? 'Leverage',
    currentRatio: labels?.currentRatio ?? 'Current ratio',
  }

  return (
    <section
      className={`relative overflow-hidden rounded-[28px] border bg-slate-950/75 p-5 shadow-[inset_0_1px_0_rgba(255,255,255,0.12),0_18px_44px_rgba(0,0,0,0.38)] ${tone.border}`}
      style={pulseStyle}
    >
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_50%_32%,var(--fragility-pulse-soft),transparent_44%),linear-gradient(145deg,rgba(15,23,42,0.35),rgba(6,18,30,0.88))]" />
      <div className="relative">
        <div className="flex items-center justify-between gap-3">
          <p className={`text-[11px] font-semibold uppercase tracking-[0.2em] ${tone.title}`}>FRAGILITY PULSE</p>
          {showLiveIndicator && (
            <span className={`inline-flex items-center gap-2 rounded-full border px-2.5 py-1 text-[10px] font-medium uppercase tracking-[0.14em] ${tone.badge}`}>
              <span className="h-1.5 w-1.5 rounded-full bg-[var(--fragility-pulse-main)] shadow-[0_0_12px_var(--fragility-pulse-glow)]" />
              Latest snapshot
            </span>
          )}
        </div>

        <div className="mt-4 flex justify-center">
          <div className="relative h-64 w-64 sm:h-72 sm:w-72">
            <svg
              className="absolute inset-0 h-full w-full overflow-visible"
              viewBox="0 0 220 220"
              role="img"
              aria-label="Fragility score pulse"
            >
              <defs>
                <filter id={glowId} x="-50%" y="-50%" width="200%" height="200%">
                  <feGaussianBlur stdDeviation="3.5" result="coloredBlur" />
                  <feMerge>
                    <feMergeNode in="coloredBlur" />
                    <feMergeNode in="SourceGraphic" />
                  </feMerge>
                </filter>
              </defs>
              <circle cx="110" cy="110" r="104" fill="var(--fragility-pulse-bg)" stroke="var(--fragility-pulse-soft)" />
              <circle
                className="fragility-pulse-wave"
                cx="110"
                cy="110"
                r="88"
                fill="none"
                stroke="var(--fragility-pulse-main)"
                strokeWidth="2"
              />
              <circle
                className="fragility-pulse-wave-secondary"
                cx="110"
                cy="110"
                r="68"
                fill="none"
                stroke="var(--fragility-pulse-secondary)"
                strokeWidth="1.5"
              />
              <circle
                className="fragility-pulse-halo"
                cx="110"
                cy="110"
                r="104"
                fill="none"
                stroke="var(--fragility-pulse-soft)"
                strokeWidth="1"
              />
              <circle
                cx="110"
                cy="110"
                r={outerRadius}
                fill="none"
                stroke="var(--fragility-pulse-track)"
                strokeWidth="9"
              />
              <circle
                className="fragility-pulse-ring"
                cx="110"
                cy="110"
                r={outerRadius}
                fill="none"
                stroke="var(--fragility-pulse-main)"
                strokeDasharray={`${scoreArcLength} ${outerCircumference}`}
                strokeLinecap="round"
                strokeWidth="9"
                filter={`url(#${glowId})`}
                transform="rotate(-90 110 110)"
              />
            </svg>

            <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
              <p className={`text-[10px] font-medium uppercase tracking-[0.18em] ${tone.softText}`}>Modeled risk index</p>
              <p className={`mt-2 text-5xl font-semibold leading-none drop-shadow-[0_0_18px_var(--fragility-pulse-glow)] sm:text-6xl ${tone.text}`}>
                {formatScore(numericScore)}
                <span className={`ml-1 align-baseline text-base font-medium ${tone.softText}`}>/{safeMaxScore}</span>
              </p>
              <div className="mt-3 h-1.5 w-28 overflow-hidden rounded-full bg-slate-950/80 ring-1 ring-white/10">
                <div className="h-full w-[var(--fragility-pulse-progress-width)] rounded-full bg-gradient-to-r from-[var(--fragility-pulse-progress-start)] via-[var(--fragility-pulse-progress-mid)] to-[var(--fragility-pulse-progress-end)] shadow-[0_0_12px_var(--fragility-pulse-glow)]" />
              </div>
            </div>
          </div>
        </div>

        <dl className="mt-4 space-y-1.5 border-t border-cyan-300/15 pt-4 text-sm text-slate-100">
          <div className="flex items-center justify-between gap-3">
            <dt className="text-slate-300">{metadataLabels.confidenceLevel}</dt>
            <dd className={`text-right ${tone.metadata}`}>
              {confidenceLevel ?? '--'} ({formatConfidence(confidenceScore)}%)
            </dd>
          </div>
          <div className="flex items-center justify-between gap-3">
            <dt className="text-slate-300">{metadataLabels.leverage}</dt>
            <dd className={`text-right ${tone.metadata}`}>{formatRatio(leverage)}</dd>
          </div>
          <div className="flex items-center justify-between gap-3">
            <dt className="text-slate-300">{metadataLabels.currentRatio}</dt>
            <dd className={`text-right ${tone.metadata}`}>{formatRatio(currentRatio)}</dd>
          </div>
        </dl>
      </div>
    </section>
  )
}
