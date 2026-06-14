import { cn } from '../../lib/utils'

type ConfidenceDialProps = {
  confidenceScore: number | null | undefined
  confidenceLevel: string | null | undefined
  compact?: boolean
}

type ConfidenceBand = 'high' | 'moderate' | 'low' | 'veryLow' | 'unknown'

const DIAL_DOTS = 56
const DIAL_CENTER = 70
const DIAL_RADIUS = 56

const BAND_LABELS: Record<Exclude<ConfidenceBand, 'unknown'>, string> = {
  high: 'High',
  moderate: 'Moderate',
  low: 'Low',
  veryLow: 'Very Low',
}

const BAND_STYLES: Record<ConfidenceBand, { dot: string; glow: string; heading: string; badge: string }> = {
  high: {
    dot: '#67e8f9',
    glow: 'rgba(103,232,249,0.42)',
    heading: 'text-cyan-100',
    badge: 'border-cyan-300/30 bg-cyan-400/10 text-cyan-100',
  },
  moderate: {
    dot: '#5eead4',
    glow: 'rgba(94,234,212,0.38)',
    heading: 'text-teal-100',
    badge: 'border-teal-300/30 bg-teal-400/10 text-teal-100',
  },
  low: {
    dot: '#fbbf24',
    glow: 'rgba(251,191,36,0.34)',
    heading: 'text-amber-100',
    badge: 'border-amber-300/30 bg-amber-400/10 text-amber-100',
  },
  veryLow: {
    dot: '#fb7185',
    glow: 'rgba(251,113,133,0.36)',
    heading: 'text-rose-100',
    badge: 'border-rose-300/30 bg-rose-400/10 text-rose-100',
  },
  unknown: {
    dot: '#94a3b8',
    glow: 'rgba(148,163,184,0.24)',
    heading: 'text-slate-100',
    badge: 'border-slate-400/30 bg-slate-500/10 text-slate-200',
  },
}

const CONFIDENCE_GUIDE = [
  { key: 'high', label: 'High', range: '75–100%' },
  { key: 'moderate', label: 'Moderate', range: '40–74%' },
  { key: 'low', label: 'Low', range: '20–39%' },
  { key: 'veryLow', label: 'Very Low', range: '0–19%' },
] as const

function toFiniteScore(value: number | null | undefined): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value))
}

function confidenceBand(score: number | null): ConfidenceBand {
  if (score == null) return 'unknown'
  if (score >= 75) return 'high'
  if (score >= 40) return 'moderate'
  if (score >= 20) return 'low'
  return 'veryLow'
}

function cleanLevel(value: string | null | undefined): string {
  return (value ?? '').replace(/[_-]+/g, ' ').trim()
}

function confidenceHeading(level: string | null | undefined, band: ConfidenceBand, hasScore: boolean): string {
  if (!hasScore) return 'Unknown confidence'

  const normalizedLevel = cleanLevel(level)
  const label = normalizedLevel || (band === 'unknown' ? 'Unknown' : BAND_LABELS[band])
  if (/\bconfidence\b/i.test(label)) return label

  return `${label} confidence`
}

export function ConfidenceDial({ confidenceScore, confidenceLevel, compact = false }: ConfidenceDialProps) {
  const numericScore = toFiniteScore(confidenceScore)
  const safeScore = numericScore == null ? 0 : clamp(numericScore, 0, 100)
  const roundedScore = Math.round(safeScore)
  const hasScore = numericScore != null
  const band = confidenceBand(hasScore ? safeScore : null)
  const tone = BAND_STYLES[band]
  const heading = confidenceHeading(confidenceLevel, band, hasScore)
  const scoreLabel = hasScore ? `${roundedScore}%` : '—%'
  const activeDots = hasScore ? Math.round((safeScore / 100) * DIAL_DOTS) : 0
  const ariaLabel = hasScore
    ? `Confidence score ${roundedScore} percent, ${heading}`
    : 'Confidence score unavailable, Unknown confidence'

  return (
    <section
      className={cn(
        'mt-4 rounded-xl border border-cyan-300/15 bg-slate-950/70 p-4 shadow-[inset_0_1px_0_rgba(255,255,255,0.08),0_16px_34px_rgba(0,0,0,0.32)]',
        !compact && 'p-5',
      )}
    >
      <p className="text-[10px] font-semibold uppercase tracking-[0.2em] text-cyan-300">UNCERTAINTY EXPLAINER</p>

      <div className={cn('mt-4 grid items-center gap-4', compact ? 'sm:grid-cols-[124px_1fr]' : 'sm:grid-cols-[150px_1fr]')}>
        <div className={cn('relative mx-auto', compact ? 'h-28 w-28' : 'h-36 w-36')}>
          <svg viewBox="0 0 140 140" role="img" aria-label={ariaLabel} className="h-full w-full overflow-visible">
            <circle cx={DIAL_CENTER} cy={DIAL_CENTER} r="47" fill="rgba(15,23,42,0.72)" stroke="rgba(103,232,249,0.12)" />
            {Array.from({ length: DIAL_DOTS }, (_, index) => {
              const angle = -90 + (index / DIAL_DOTS) * 360
              const radians = (angle * Math.PI) / 180
              const x = DIAL_CENTER + Math.cos(radians) * DIAL_RADIUS
              const y = DIAL_CENTER + Math.sin(radians) * DIAL_RADIUS
              const isActive = index < activeDots

              return (
                <circle
                  key={`confidence-dot-${index}`}
                  cx={x}
                  cy={y}
                  r={isActive ? 2.9 : 2.35}
                  fill={isActive ? tone.dot : 'rgba(148,163,184,0.28)'}
                  opacity={isActive ? 1 : 0.7}
                />
              )
            })}
            <circle
              cx={DIAL_CENTER}
              cy={DIAL_CENTER}
              r={DIAL_RADIUS}
              fill="none"
              stroke={tone.dot}
              strokeOpacity={hasScore ? 0.18 : 0.08}
              strokeWidth="12"
              style={{ filter: `drop-shadow(0 0 12px ${tone.glow})` }}
            />
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
            <p className={cn('font-semibold leading-none text-slate-50', compact ? 'text-2xl' : 'text-3xl')}>{scoreLabel}</p>
            <p className="mt-0.5 text-[9px] font-medium uppercase tracking-[0.12em] text-slate-300">Confidence</p>
          </div>
        </div>

        <div>
          <h3 className={cn('text-base font-semibold', tone.heading)}>{heading}</h3>
          <p className="mt-2 text-sm leading-6 text-slate-300">
            The score is based on partial data and model estimates. Actual risk may be higher or lower.
          </p>
          <span className={cn('mt-3 inline-flex rounded-full border px-2.5 py-1 text-[10px] font-medium uppercase tracking-[0.14em]', tone.badge)}>
            {hasScore ? `${scoreLabel} confidence score` : 'Confidence score unavailable'}
          </span>
        </div>
      </div>

      <div className="mt-4 border-t border-cyan-300/15 pt-3" aria-label="Confidence level guide">
        <div className="flex flex-wrap gap-2 text-xs">
          {CONFIDENCE_GUIDE.map((item) => {
            const itemTone = BAND_STYLES[item.key]

            return (
              <div key={item.key} className="flex items-center gap-2 rounded-lg border border-white/10 bg-black/20 px-2.5 py-2 text-slate-200">
                <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: itemTone.dot }} aria-hidden="true" />
                <span className="font-medium">{item.label}</span>
                <span className="text-slate-400">{item.range}</span>
              </div>
            )
          })}
        </div>
      </div>
    </section>
  )
}
