import type {
  ApiResponse,
  CompanyBalanceSheet,
  CompanyDetail,
  CompanyInsight,
  CompanyListItem,
  CompanyScoringTrends,
  DashboardInitial,
  DashboardOverview,
  HistoryPoint,
  KpiSummary,
  LanguageOption,
  Market,
  MarketCompanyItem,
  PeerRiskConstellationResponse,
  StartupStatus,
} from '../types/fragilityMonitor'

const API_ROOT = '/api'

function toQuery(params: Record<string, string | number | undefined | null>): string {
  const searchParams = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      searchParams.set(key, String(value))
    }
  })
  return searchParams.toString()
}

async function request<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${API_ROOT}${path}`, { signal })
  if (!response.ok) {
    throw new Error(`Request failed: ${response.status}`)
  }
  const payload = (await response.json()) as ApiResponse<T>
  return payload.data
}

function filenameFromContentDisposition(header: string | null): string | null {
  if (!header) return null
  const encodedMatch = header.match(/filename\*=UTF-8''([^;]+)/i)
  if (encodedMatch?.[1]) {
    try {
      return decodeURIComponent(encodedMatch[1])
    } catch {
      return encodedMatch[1]
    }
  }

  const quotedMatch = header.match(/filename="([^"]+)"/i)
  if (quotedMatch?.[1]) return quotedMatch[1]

  const plainMatch = header.match(/filename=([^;]+)/i)
  return plainMatch?.[1]?.trim() ?? null
}

async function responseErrorMessage(response: Response): Promise<string> {
  try {
    const payload = await response.json() as { error?: { message?: string }; detail?: string }
    return payload.error?.message ?? payload.detail ?? `Request failed: ${response.status}`
  } catch {
    return `Request failed: ${response.status}`
  }
}

export async function fetchOverview(year: number, language = 'en'): Promise<DashboardOverview> {
  return request<DashboardOverview>(`/dashboard/overview?${toQuery({ year, language })}`)
}

export async function fetchDashboardInitial(year: number, language = 'en'): Promise<DashboardInitial> {
  return request<DashboardInitial>(`/dashboard/initial?${toQuery({ year, language })}`)
}

export async function fetchMarkets(language = 'en', signal?: AbortSignal): Promise<Market[]> {
  return request<Market[]>(`/markets?${toQuery({ language })}`, signal)
}

export async function fetchLanguages(signal?: AbortSignal): Promise<LanguageOption[]> {
  return request<LanguageOption[]>('/languages', signal)
}

export async function fetchStartupStatus(signal?: AbortSignal): Promise<StartupStatus> {
  const response = await fetch(`${API_ROOT}/startup-status`, { signal })
  if (!response.ok) {
    throw new Error(`Request failed: ${response.status}`)
  }
  const payload = (await response.json()) as ApiResponse<StartupStatus> | StartupStatus
  if (payload && typeof payload === 'object' && 'data' in payload) {
    return (payload as ApiResponse<StartupStatus>).data
  }
  return payload as StartupStatus
}

export async function fetchKpis(params: {
  year: number
  search: string
  sector: string
  asset: string
  fragilityMin: number
  confidenceMin: number
  riskLevel: string
  countryId: string | null
  language?: string
  signal?: AbortSignal
}): Promise<KpiSummary> {
  return request<KpiSummary>(
    `/dashboard/kpis?${toQuery({
      year: params.year,
      search: params.search,
      sector: params.sector,
      asset: params.asset,
      fragilityMin: params.fragilityMin,
      confidenceMin: params.confidenceMin,
      riskLevel: params.riskLevel,
      countryId: params.countryId,
      language: params.language,
    })}`,
    params.signal,
  )
}

export async function fetchCompanies(params: {
  year: number
  search: string
  sector: string
  asset: string
  fragilityMin: number
  confidenceMin: number
  riskLevel: string
  countryId: string | null
  sort?: 'fragility_desc' | 'fragility_asc' | 'assets_desc' | 'assets_asc' | 'confidence_desc' | 'confidence_asc'
  limit?: number
  language?: string
  signal?: AbortSignal
}): Promise<CompanyListItem[]> {
  return request<CompanyListItem[]>(
    `/companies?${toQuery({
      year: params.year,
      search: params.search,
      sector: params.sector,
      asset: params.asset,
      fragilityMin: params.fragilityMin,
      confidenceMin: params.confidenceMin,
      riskLevel: params.riskLevel,
      countryId: params.countryId,
      sort: params.sort ?? 'fragility_desc',
      limit: params.limit ?? 50,
      offset: 0,
      language: params.language,
    })}`,
    params.signal,
  )
}

export async function fetchMarketCompanies(params: {
  marketId: string
  year: number
  search: string
  sector: string
  asset: string
  language?: string
  signal?: AbortSignal
}): Promise<MarketCompanyItem[]> {
  return request<MarketCompanyItem[]>(
    `/markets/${params.marketId}/companies?${toQuery({
      year: params.year,
      search: params.search,
      sector: params.sector,
      asset: params.asset,
      language: params.language,
    })}`,
    params.signal,
  )
}

export async function fetchCompanyScoringTrends(companyId: string, signal?: AbortSignal): Promise<CompanyScoringTrends> {
  return request<CompanyScoringTrends>(`/companies/${companyId}/scoring-trends`, signal)
}

export async function fetchPeerRiskConstellation(
  companyId: string,
  signal?: AbortSignal,
): Promise<PeerRiskConstellationResponse | null> {
  try {
    const response = await fetch(`${API_ROOT}/companies/${encodeURIComponent(companyId)}/peer-risk-constellation?provider=local`, { signal })
    if (!response.ok) return null
    const payload = (await response.json()) as ApiResponse<PeerRiskConstellationResponse> | PeerRiskConstellationResponse
    if (payload && typeof payload === 'object' && 'data' in payload) {
      return (payload as ApiResponse<PeerRiskConstellationResponse>).data
    }
    return payload as PeerRiskConstellationResponse
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw error
    }
    return null
  }
}

export async function fetchCompanyDetail(params: {
  companyId: string
  year: number
  language?: string
  signal?: AbortSignal
}): Promise<CompanyDetail> {
  return request<CompanyDetail>(
    `/companies/${params.companyId}?${toQuery({ year: params.year, language: params.language })}`,
    params.signal,
  )
}

export async function fetchCompanyInsight(params: {
  companyId: string
  year: number
  language?: string
  signal?: AbortSignal
}): Promise<CompanyInsight> {
  return request<CompanyInsight>(
    `/companies/${params.companyId}/insight?${toQuery({ year: params.year, language: params.language })}`,
    params.signal,
  )
}

export async function fetchCompanyHistory(params: {
  companyId: string
  fromYear?: number
  toYear?: number
  language?: string
  signal?: AbortSignal
}): Promise<HistoryPoint[]> {
  return request<HistoryPoint[]>(
    `/companies/${params.companyId}/history?${toQuery({
      fromYear: params.fromYear,
      toYear: params.toYear,
      language: params.language,
    })}`,
    params.signal,
  )
}

export async function fetchCompanyBalanceSheet(params: {
  companyId: string
  year: number
  language?: string
  signal?: AbortSignal
}): Promise<CompanyBalanceSheet> {
  return request<CompanyBalanceSheet>(
    `/companies/${params.companyId}/balance-sheet?${toQuery({ year: params.year, language: params.language })}`,
    params.signal,
  )
}

export async function fetchCompanyBundle(params: {
  companyId: string
  year: number
  historyToYear?: number
  language?: string
  signal?: AbortSignal
}): Promise<{
  detail: CompanyDetail
  insight: CompanyInsight
  history: HistoryPoint[]
  balanceSheet: CompanyBalanceSheet
  scoringTrends: Promise<CompanyScoringTrends | null>
  peerConstellation: Promise<PeerRiskConstellationResponse | null>
}> {
  const scoringTrends = fetchCompanyScoringTrends(params.companyId, params.signal).catch(() => null)
  const peerConstellation = fetchPeerRiskConstellation(params.companyId, params.signal).catch(() => null)
  const [detail, insight, history, balanceSheet] = await Promise.all([
    fetchCompanyDetail(params),
    fetchCompanyInsight(params),
    fetchCompanyHistory({
      companyId: params.companyId,
      fromYear: 2017,
      toYear: params.historyToYear ?? params.year,
      language: params.language,
      signal: params.signal,
    }),
    fetchCompanyBalanceSheet(params),
  ])

  return { detail, insight, history, balanceSheet, scoringTrends, peerConstellation }
}

export async function downloadLatestCompanyReport(params: {
  companyId: string
  lookbackDays?: number
  signal?: AbortSignal
}): Promise<{ blob: Blob; filename: string; fiscalYear: string | null; cache: string | null }> {
  const response = await fetch(
    `${API_ROOT}/m5/reports/company?${toQuery({
      companyId: params.companyId,
      lookbackDays: params.lookbackDays ?? 365,
    })}`,
    { signal: params.signal },
  )
  if (!response.ok) {
    throw new Error(await responseErrorMessage(response))
  }

  const blob = await response.blob()
  return {
    blob,
    filename: filenameFromContentDisposition(response.headers.get('content-disposition')) ?? 'fragility-report.pdf',
    fiscalYear: response.headers.get('x-report-fiscal-year'),
    cache: response.headers.get('x-report-cache'),
  }
}
