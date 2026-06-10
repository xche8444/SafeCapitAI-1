import type { ScoringTrendPoint } from '../../types/fragilityMonitor'

type SparklineTone = 'liquidity' | 'debt' | 'refinancing' | 'neutral'

type MiniSparklineProps = {
  points: Array<ScoringTrendPoint | { period: string; score?: number | null }>
  tone?: SparklineTone
  width?: number
  height?: number
  min?: number
  max?: number
  showAxisLabels?: boolean
  ariaLabel?: string
  className?: string
}

type ValidPoint = {
  period: string
  score: number
}

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value))
}

function formatScore(value: number): string {
  return new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(value)
}

function averageScore(points: ValidPoint[]): number {
  return points.reduce((sum, point) => sum + point.score, 0) / points.length
}

function textPosition(point: { x: number; y: number }, width: number, height: number, preferredSide: 'above' | 'below'): { x: number; y: number } {
  const x = clamp(point.x, 18, width - 18)
  const y = preferredSide === 'above' ? point.y - 6 : point.y + 11
  return { x, y: clamp(y, 10, height - 6) }
}

export function MiniSparkline({
  points,
  tone = 'neutral',
  width = 112,
  height = 44,
  min = 0,
  max = 100,
  showAxisLabels = false,
  ariaLabel,
  className,
}: MiniSparklineProps) {
  const classes = ['mini-sparkline', `mini-sparkline--${tone}`, className].filter(Boolean).join(' ')
  const effectiveMin = Number.isFinite(min) ? min : 0
  const rawMax = Number.isFinite(max) ? max : 100
  const effectiveMax = rawMax > effectiveMin ? rawMax : effectiveMin + 1
  const validPoints: ValidPoint[] = points
    .map((point) => ({ period: point.period, score: point.score }))
    .filter((point): point is ValidPoint => point.score != null && Number.isFinite(point.score))

  if (validPoints.length < 2) {
    return null
  }

  const shouldShowAxisLabels = showAxisLabels && width >= 96 && height >= 40
  const padding = {
    top: 6,
    right: 6,
    bottom: shouldShowAxisLabels ? 14 : 6,
    left: 6,
  }
  const innerWidth = Math.max(1, width - padding.left - padding.right)
  const innerHeight = Math.max(1, height - padding.top - padding.bottom)
  const centerY = padding.top + innerHeight / 2
  const boundedPoints = validPoints.map((point) => ({
    ...point,
    score: clamp(point.score, effectiveMin, effectiveMax),
  }))
  const recordedAverage = clamp(averageScore(boundedPoints), effectiveMin, effectiveMax)
  const maxDeviation = Math.max(...boundedPoints.map((point) => Math.abs(point.score - recordedAverage)))
  const minimumRadius = (effectiveMax - effectiveMin) * 0.06
  const radius = Math.max(maxDeviation, minimumRadius, 1)
  const coordinates = validPoints.map((point, index) => {
    const x = padding.left + (index / (validPoints.length - 1)) * innerWidth
    const boundedScore = clamp(point.score, effectiveMin, effectiveMax)
    const y = clamp(
      centerY - ((boundedScore - recordedAverage) / radius) * (innerHeight / 2),
      padding.top,
      padding.top + innerHeight,
    )
    return { ...point, x, y }
  })
  const polylinePoints = coordinates.map((point) => `${point.x.toFixed(2)},${point.y.toFixed(2)}`).join(' ')
  const latest = validPoints[validPoints.length - 1]
  const first = validPoints[0]
  const last = validPoints[validPoints.length - 1]
  const highestPoint = coordinates.reduce((best, point) => (point.score > best.score ? point : best), coordinates[0])
  const lowestPoint = coordinates.reduce((best, point) => (point.score < best.score ? point : best), coordinates[0])
  const highLabelPosition = textPosition(highestPoint, width, height, 'below')
  const lowLabelPosition = textPosition(lowestPoint, width, height, 'above')
  const showSingleExtremumLabel = highestPoint.score === lowestPoint.score

  return (
    <span className={classes} style={{ width, height }}>
      <svg
        width={width}
        height={height}
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label={ariaLabel ?? `Trend, highest score ${formatScore(highestPoint.score)}, lowest score ${formatScore(lowestPoint.score)}, latest score ${formatScore(latest.score)}`}
        focusable="false"
      >
        <line
          x1={padding.left}
          x2={width - padding.right}
          y1={centerY}
          y2={centerY}
          className="mini-sparkline__axis"
          aria-hidden="true"
        />
        <polyline
          points={polylinePoints}
          fill="none"
          className="mini-sparkline__line"
          aria-hidden="true"
        />
        {coordinates.map((point) => (
          <circle
            key={`${point.period}-${point.x}`}
            cx={point.x}
            cy={point.y}
            r={2.1}
            className="mini-sparkline__dot"
            aria-hidden="true"
          />
        ))}
        <text x={highLabelPosition.x} y={highLabelPosition.y} textAnchor="middle" className="mini-sparkline__extreme" aria-hidden="true">
          {formatScore(highestPoint.score)}
        </text>
        {!showSingleExtremumLabel && (
          <text x={lowLabelPosition.x} y={lowLabelPosition.y} textAnchor="middle" className="mini-sparkline__extreme" aria-hidden="true">
            {formatScore(lowestPoint.score)}
          </text>
        )}
        {shouldShowAxisLabels && (
          <>
            <text x={padding.left} y={height - 3} className="mini-sparkline__label" aria-hidden="true">
              {first.period}
            </text>
            {last.period !== first.period && (
              <text x={width - padding.right} y={height - 3} textAnchor="end" className="mini-sparkline__label" aria-hidden="true">
                {last.period}
              </text>
            )}
          </>
        )}
      </svg>
    </span>
  )
}
