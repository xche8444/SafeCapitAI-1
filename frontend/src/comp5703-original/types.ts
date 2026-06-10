export type ApiResponse<T> = {
  data: T
  meta?: Record<string, unknown>
}

export type Market = {
  id: string
  name: string
  lat: number
  lon: number
  companyCount: number
}

export type Snapshot = {
  year: number
  assets: number
  liabilities?: number
  equity?: number
  fragility: number
  fragilityScore: number
  confidence: number
  confidenceScore: number
  leverage?: number
  currentRatio?: number
  intangibleRatio?: number
  shortTermDebt?: number
  longTermDebt?: number
  totalDebt?: number
  payables?: number
  deferredItems?: number
  otherLiabilities?: number
}

export type CompanyListItem = {
  id: string
  stockCode?: string | null
  name: string
  countryId: string
  country: string
  sector: string
  riskLevel: string
  riskState: string
  snapshot: Snapshot
  sparklineYears: number[]
  sparklineFragility: number[]
}

export type ReasonTag = {
  label: string
  value: string
}

export type KpiSummary = {
  year: number
  companyCount: number
  highFragilityCount: number
  highFragilityThreshold: number
  averageConfidence: number
}

export type LanguageOption = {
  code: string
  name: string
}

export type FilterMetadata = {
  years: number[]
  sectors: string[]
  assetBuckets: string[]
  riskLevels?: string[]
  languages?: LanguageOption[]
}

export type CompanyDetail = {
  id: string
  stockCode?: string | null
  name: string
  countryId: string
  country: string
  sector: string
  snapshot: Snapshot
  confidenceLevel: string
  riskLevel: string
  riskState: string
  fragilityScore: number
  confidenceScore: number
}

export type CompanyInsight = {
  companyId: string
  year: number
  summary: string
  aiExplanation: string
  riskLevel: string
  riskState: string
  confidenceLevel: string
  reasonTags: ReasonTag[]
  topRiskDrivers: ReasonTag[]
}

export type HistoryPoint = {
  year: number
  fragility: number
  confidence: number
  assets: number
  totalDebt: number
  currentRatio: number
  leverage: number
}

export type ScoringTrendPoint = {
  period: string
  score: number | null
}

export type ScoringRuleTrend = {
  id: string
  label: string
  description: string
  currentScore: number | null
  history: ScoringTrendPoint[]
}

export type ScoringCategoryTrend = {
  id: string
  label: string
  currentScore: number | null
  history: ScoringTrendPoint[]
  rules: ScoringRuleTrend[]
}

export type CompanyScoringTrends = {
  companyId: string
  asOf: string | null
  categories: ScoringCategoryTrend[]
}

export type PeerRiskConstellationAxis = {
  id: 'liquidity' | 'debt' | 'refinancing' | string
  label: string
  description?: string | null
  min: number
  max: number
}

export type PeerRiskConstellationPoint = {
  companyId: string
  ticker?: string | null
  name?: string | null
  x: number
  y: number
  categoryScores?: Record<string, number | null>
}

export type PeerRiskConstellationResponse = {
  companyId: string
  renderable: boolean
  reason?: string | null
  candidateCount: number
  preservedPeerCount: number
  omittedPeerCount: number
  axisPair: {
    x: PeerRiskConstellationAxis
    y: PeerRiskConstellationAxis
  } | null
  selected: PeerRiskConstellationPoint | null
  peers: PeerRiskConstellationPoint[]
}

export type CompanyBalanceSheet = {
  companyId: string
  year: number
  assets: number
  liabilities: number
  equity: number
  assetsBreakdown: Record<string, number>
  liabilitiesBreakdown: Record<string, number>
  equityBreakdown: Record<string, number>
}

export type MarketSummary = {
  id: string
  name: string
  companyCount: number
  averageFragility: number
  averageConfidence: number
  highFragilityCount: number
  summary: string
}

export type DashboardOverview = {
  year: number
  defaultMarketId: string
  defaultCompanyId: string
  kpis: KpiSummary
  filters: FilterMetadata
  marketSummary: MarketSummary
  companies: CompanyListItem[]
  companyDetail: CompanyDetail
  companyInsight: CompanyInsight
  companyHistory: HistoryPoint[]
  companyBalanceSheet: CompanyBalanceSheet
}

export type DashboardInitial = {
  year: number
  defaultMarketId: string
  defaultCompanyId: string
  kpis: KpiSummary
  filters: FilterMetadata
  marketSummary: MarketSummary
  companies: CompanyListItem[]
}

export type MarketCompanyItem = {
  id: string
  stockCode?: string | null
  name: string
  sector: string
  riskLevel: string
  riskState: string
  snapshot: Snapshot
}

export type StartupStatus = {
  state: string
  totalSteps: number
  completedSteps: number
  progress: number
  currentStep: string
  message: string
  ready: boolean
  startedAt?: number | null
  finishedAt?: number | null
}
