import type { PeerRiskConstellationPoint, PeerRiskConstellationResponse } from '../types/fragilityMonitor'

export function isFinitePeerRiskNumber(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value)
}

export function getValidPeerConstellationPeers(data: PeerRiskConstellationResponse): PeerRiskConstellationPoint[] {
  return data.peers.filter((peer) => isFinitePeerRiskNumber(peer.x) && isFinitePeerRiskNumber(peer.y))
}

export function hasRenderablePeerConstellation(data?: PeerRiskConstellationResponse | null): data is PeerRiskConstellationResponse {
  if (!data?.renderable || !data.axisPair || !data.selected) return false
  if (!isFinitePeerRiskNumber(data.selected.x) || !isFinitePeerRiskNumber(data.selected.y)) return false
  return getValidPeerConstellationPeers(data).length >= 3
}
