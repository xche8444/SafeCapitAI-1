import { useState } from 'react'
import type { PeerRiskConstellationPoint, PeerRiskConstellationResponse } from '../../types/fragilityMonitor'
import { getValidPeerConstellationPeers, hasRenderablePeerConstellation } from '../../lib/fragilityMonitorPeerRiskConstellation'

type PeerRiskConstellationProps = {
  data: PeerRiskConstellationResponse
  height?: number
  compact?: boolean
}

const SVG_WIDTH = 440
const SVG_HEIGHT = 300
const PLOT = {
  left: 54,
  right: 24,
  top: 24,
  bottom: 56,
}
const MAX_PEER_LABEL_LENGTH = 30

function pointLabel(point: PeerRiskConstellationPoint): string {
  return point.ticker?.trim() || point.name?.trim() || point.companyId
}

function peerName(point: PeerRiskConstellationPoint): string {
  return point.name?.trim() || point.ticker?.trim() || point.companyId
}

function truncateLabel(value: string): string {
  return value.length > MAX_PEER_LABEL_LENGTH ? `${value.slice(0, MAX_PEER_LABEL_LENGTH - 1)}...` : value
}

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value))
}

export function PeerRiskConstellation({ data, height, compact = false }: PeerRiskConstellationProps) {
  const [hoveredPeerId, setHoveredPeerId] = useState<string | null>(null)

  if (!hasRenderablePeerConstellation(data)) return null

  const axisPair = data.axisPair
  const selected = data.selected
  if (!axisPair || !selected) return null

  const { x: xAxis, y: yAxis } = axisPair
  const xMin = Number.isFinite(xAxis.min) ? xAxis.min : 0
  const xMax = Number.isFinite(xAxis.max) ? xAxis.max : 100
  const yMin = Number.isFinite(yAxis.min) ? yAxis.min : 0
  const yMax = Number.isFinite(yAxis.max) ? yAxis.max : 100
  if (xMax <= xMin || yMax <= yMin) return null

  const peers = getValidPeerConstellationPeers(data)
  const plotWidth = SVG_WIDTH - PLOT.left - PLOT.right
  const plotHeight = SVG_HEIGHT - PLOT.top - PLOT.bottom
  const chartHeight = height ?? (compact ? 260 : 300)
  const selectedLabel = pointLabel(selected)
  const canShowMidpoint = xMin === 0 && xMax === 100 && yMin === 0 && yMax === 100

  const toSvgPoint = (point: PeerRiskConstellationPoint): { x: number; y: number } => {
    const x = clamp(point.x, xMin, xMax)
    const y = clamp(point.y, yMin, yMax)
    return {
      x: PLOT.left + ((x - xMin) / (xMax - xMin)) * plotWidth,
      y: PLOT.top + (1 - (y - yMin) / (yMax - yMin)) * plotHeight,
    }
  }

  const selectedSvg = toSvgPoint(selected)
  const selectedAnchor = selectedSvg.x > SVG_WIDTH - 120 ? 'end' : 'start'
  const selectedLabelX = selectedAnchor === 'end' ? selectedSvg.x - 12 : selectedSvg.x + 12
  const hoveredPeer = peers.find((peer) => peer.companyId === hoveredPeerId) ?? null
  const hoveredPeerSvg = hoveredPeer ? toSvgPoint(hoveredPeer) : null
  const hoveredLabel = hoveredPeer ? truncateLabel(peerName(hoveredPeer)) : ''
  const tooltipWidth = Math.min(220, Math.max(82, hoveredLabel.length * 6.8 + 24))
  const tooltipHeight = 28
  const tooltipX = hoveredPeerSvg
    ? clamp(
      hoveredPeerSvg.x + tooltipWidth + 14 > SVG_WIDTH ? hoveredPeerSvg.x - tooltipWidth - 12 : hoveredPeerSvg.x + 12,
      8,
      SVG_WIDTH - tooltipWidth - 8,
    )
    : 0
  const tooltipY = hoveredPeerSvg
    ? clamp(
      hoveredPeerSvg.y - tooltipHeight - 10 < 8 ? hoveredPeerSvg.y + 12 : hoveredPeerSvg.y - tooltipHeight - 10,
      8,
      SVG_HEIGHT - tooltipHeight - 8,
    )
    : 0

  return (
    <section className="peer-constellation-card flex h-full min-h-0 flex-col rounded-xl border border-cyan-300/20 bg-slate-950/55 p-4 shadow-[inset_0_1px_0_rgba(125,211,252,0.08)]">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-slate-100">Peer-Risk Constellation</h3>
          <p className="mt-1 text-xs text-slate-400">
            Best available comparison: {yAxis.label} vs {xAxis.label}
          </p>
        </div>
        <div className="rounded-full border border-cyan-300/25 bg-cyan-400/10 px-2.5 py-1 text-[10px] font-medium uppercase tracking-wider text-cyan-100">
          {data.preservedPeerCount} peers
        </div>
      </div>

      <svg
        viewBox={`0 0 ${SVG_WIDTH} ${SVG_HEIGHT}`}
        className="mt-3 w-full min-w-0 flex-1"
        style={{ minHeight: chartHeight }}
        role="img"
        aria-label="Peer comparison scatterplot showing selected company against similar companies."
      >
        <defs>
          <filter id="peer-constellation-selected-glow" x="-80%" y="-80%" width="260%" height="260%">
            <feGaussianBlur stdDeviation="4" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        <rect
          x={PLOT.left}
          y={PLOT.top}
          width={plotWidth}
          height={plotHeight}
          rx="10"
          fill="rgba(2,6,23,0.42)"
          stroke="rgba(103,232,249,0.16)"
        />

        {[0, 25, 50, 75, 100].map((tick) => {
          const x = PLOT.left + ((tick - xMin) / (xMax - xMin)) * plotWidth
          const y = PLOT.top + (1 - (tick - yMin) / (yMax - yMin)) * plotHeight
          const inXRange = tick >= xMin && tick <= xMax
          const inYRange = tick >= yMin && tick <= yMax
          return (
            <g key={`grid-${tick}`}>
              {inXRange && (
                <>
                  <line x1={x} x2={x} y1={PLOT.top} y2={PLOT.top + plotHeight} stroke="rgba(148,163,184,0.12)" />
                  <text x={x} y={PLOT.top + plotHeight + 18} textAnchor="middle" className="fill-slate-400 text-[10px]">
                    {tick}
                  </text>
                </>
              )}
              {inYRange && (
                <>
                  <line x1={PLOT.left} x2={PLOT.left + plotWidth} y1={y} y2={y} stroke="rgba(148,163,184,0.12)" />
                  <text x={PLOT.left - 12} y={y + 4} textAnchor="end" className="fill-slate-400 text-[10px]">
                    {tick}
                  </text>
                </>
              )}
            </g>
          )
        })}

        {canShowMidpoint && (
          <>
            <line x1={PLOT.left + plotWidth / 2} x2={PLOT.left + plotWidth / 2} y1={PLOT.top} y2={PLOT.top + plotHeight} stroke="rgba(34,211,238,0.34)" strokeDasharray="5 5" />
            <line x1={PLOT.left} x2={PLOT.left + plotWidth} y1={PLOT.top + plotHeight / 2} y2={PLOT.top + plotHeight / 2} stroke="rgba(34,211,238,0.34)" strokeDasharray="5 5" />
          </>
        )}

        {peers.map((peer) => {
          const point = toSvgPoint(peer)
          const isHovered = hoveredPeerId === peer.companyId
          return (
            <g key={peer.companyId}>
              <circle
                cx={point.x}
                cy={point.y}
                r={isHovered ? 7 : 5}
                fill={isHovered ? 'rgba(148,213,255,0.88)' : 'rgba(125,150,178,0.72)'}
                stroke={isHovered ? 'rgba(191,244,255,0.85)' : 'rgba(191,219,254,0.34)'}
                strokeWidth={isHovered ? 1.8 : 1.2}
                className="peer-constellation-peer-dot cursor-help"
                onMouseEnter={() => setHoveredPeerId(peer.companyId)}
                onMouseLeave={() => setHoveredPeerId((current) => (current === peer.companyId ? null : current))}
              />
            </g>
          )
        })}

        {hoveredPeer && hoveredPeerSvg && (
          <g className="peer-constellation-tooltip pointer-events-none">
            <rect
              x={tooltipX}
              y={tooltipY}
              width={tooltipWidth}
              height={tooltipHeight}
              rx="7"
              fill="rgba(2,6,23,0.94)"
              stroke="rgba(103,232,249,0.42)"
            />
            <text
              x={tooltipX + tooltipWidth / 2}
              y={tooltipY + 18}
              textAnchor="middle"
              className="fill-slate-100 text-[11px] font-medium"
            >
              {hoveredLabel}
            </text>
          </g>
        )}

        <g filter="url(#peer-constellation-selected-glow)">
          <circle cx={selectedSvg.x} cy={selectedSvg.y} r="11" fill="rgba(34,211,238,0.16)" stroke="rgba(103,232,249,0.88)" strokeWidth="2.2" />
          <circle cx={selectedSvg.x} cy={selectedSvg.y} r="4.6" fill="rgba(165,243,252,0.98)" />
        </g>
        <text
          x={selectedLabelX}
          y={Math.max(PLOT.top + 14, selectedSvg.y - 10)}
          textAnchor={selectedAnchor}
          className="fill-cyan-100 text-[11px] font-semibold"
        >
          {selectedLabel}
        </text>

        <text x={PLOT.left + plotWidth / 2} y={SVG_HEIGHT - 12} textAnchor="middle" className="fill-slate-300 text-[11px] font-medium">
          {xAxis.label}
        </text>
        <text
          x="14"
          y={PLOT.top + plotHeight / 2}
          textAnchor="middle"
          transform={`rotate(-90 14 ${PLOT.top + plotHeight / 2})`}
          className="fill-slate-300 text-[11px] font-medium"
        >
          {yAxis.label}
        </text>
      </svg>

      <div className="mt-3 grid gap-2 text-xs text-slate-300 sm:grid-cols-3">
        <span className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full border border-cyan-200 bg-cyan-200 shadow-[0_0_10px_rgba(103,232,249,0.65)]" />Selected company</span>
        <span className="flex items-center gap-2"><span className="h-2.5 w-2.5 rounded-full bg-slate-400/70" />Peer companies</span>
        <span className="text-cyan-100">{data.preservedPeerCount} preserved peers</span>
      </div>

      <p className="mt-3 text-xs leading-5 text-slate-400">
        Showing {data.preservedPeerCount} of {data.candidateCount} similar companies with both selected scores.
        {data.omittedPeerCount > 0 && (
          <> {data.omittedPeerCount} omitted because one or both selected scores were missing.</>
        )}
      </p>
    </section>
  )
}
