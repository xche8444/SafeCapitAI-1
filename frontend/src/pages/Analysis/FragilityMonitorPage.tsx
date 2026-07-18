import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { geoDistance, geoGraticule10, geoOrthographic, geoPath } from 'd3-geo'
import { Download, Languages, Loader2 } from 'lucide-react'
import { feature } from 'topojson-client'
import {
  downloadLatestCompanyReport,
  fetchCompanies,
  fetchCompanyBalanceSheet,
  fetchCompanyDetail,
  fetchCompanyHistory,
  fetchCompanyInsight,
  fetchCompanyScoringTrends,
  fetchDashboardInitial,
  fetchKpis,
  fetchLanguages,
  fetchMarketCompanies,
  fetchMarkets,
  fetchPeerRiskConstellation,
  fetchStartupStatus,
} from '../../services/fragilityMonitorApi'
import { Badge } from '../../components/fragility-monitor/ui/badge'
import { Button } from '../../components/fragility-monitor/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../../components/fragility-monitor/ui/card'
import { Input } from '../../components/fragility-monitor/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '../../components/fragility-monitor/ui/select'
import { Slider } from '../../components/fragility-monitor/ui/slider'
import { ConfidenceDial } from '../../components/fragility-monitor/ConfidenceDial'
import { FinancialScoringRadar } from '../../components/fragility-monitor/FinancialScoringRadar'
import { FragilityPulseScore } from '../../components/fragility-monitor/FragilityPulseScore'
import { cn } from '../../lib/utils'
import type {
  CompanyBalanceSheet,
  CompanyDetail,
  CompanyInsight,
  CompanyListItem,
  CompanyScoringTrends,
  HistoryPoint,
  KpiSummary,
  LanguageOption,
  Market,
  MarketCompanyItem,
  PeerRiskConstellationResponse,
  StartupStatus,
} from '../../types/fragilityMonitor'

type FilterState = {
  search: string
  sector: string
  asset: string
  fragilityMin: number
  confidenceMin: number
  riskLevel: string
  sort: CompanySort
}

type CompanySort = 'fragility_desc' | 'fragility_asc' | 'assets_desc' | 'assets_asc' | 'confidence_desc' | 'confidence_asc'

type CompanyYearBundle = {
  detail: CompanyDetail
  insight: CompanyInsight | null
  balanceSheet?: CompanyBalanceSheet | null
}

type CompanyCacheEntry = {
  byYear: Record<number, CompanyYearBundle>
  history: HistoryPoint[]
  scoringTrends?: CompanyScoringTrends | null
  peerConstellation?: PeerRiskConstellationResponse | null
}

type ReportDownloadState = 'idle' | 'generating' | 'complete' | 'error'

function normalizeRiskLevel(riskLevel?: string, riskState?: string): 'fragile' | 'warning' | 'stable' {
  const normalizedLevel = (riskLevel ?? '').trim().toLowerCase()
  const normalizedState = (riskState ?? '').trim().toLowerCase()
  if (['fragile', 'high', 'critical'].includes(normalizedLevel) || normalizedState === 'fragile') return 'fragile'
  if (['elevated', 'watch', 'warning'].includes(normalizedLevel) || normalizedState === 'under pressure') return 'warning'
  return 'stable'
}

function riskClass(riskLevel?: string, riskState?: string): string {
  const tone = normalizeRiskLevel(riskLevel, riskState)
  if (tone === 'fragile') return 'bg-rose-500/20 text-rose-200 border-rose-300/30'
  if (tone === 'warning') return 'bg-amber-500/20 text-amber-200 border-amber-300/30'
  return 'bg-emerald-500/20 text-emerald-200 border-emerald-300/30'
}

function normalizeSearchValue(value: string): string {
  return value.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()
}

function searchTerms(value: string): string[] {
  return normalizeSearchValue(value).split(/\s+/).filter(Boolean)
}

function stockCodeFromCompany(company: Pick<CompanyListItem | MarketCompanyItem, 'id' | 'stockCode'>): string {
  if (company.stockCode) return company.stockCode
  const [, encodedCode = ''] = company.id.split(':')
  try {
    return decodeURIComponent(encodedCode)
  } catch {
    return encodedCode
  }
}

function confidenceBarClass(value: number): string {
  if (value >= 80) return 'bg-gradient-to-r from-emerald-200 via-cyan-200 to-emerald-300 shadow-[0_0_10px_rgba(110,231,183,0.55)]'
  if (value >= 60) return 'bg-gradient-to-r from-amber-200 via-yellow-200 to-amber-300 shadow-[0_0_10px_rgba(251,191,36,0.45)]'
  return 'bg-gradient-to-r from-rose-200 via-red-200 to-rose-300 shadow-[0_0_10px_rgba(251,113,133,0.45)]'
}

function toSparklinePoints(values: number[]): string {
  if (!values.length) return ''
  const min = Math.min(...values)
  const max = Math.max(...values)
  const xPadding = 10
  const yPadding = 14
  return values
    .map((value, index) => {
      const ratio = (value - min) / (max - min || 1)
      const x = values.length === 1 ? 50 : xPadding + (index / (values.length - 1)) * (100 - xPadding * 2)
      const y = yPadding + (1 - ratio) * (100 - yPadding * 2)
      return `${x},${y}`
    })
    .join(' ')
}

function toMoney(value?: number | null): string {
  if (value == null) return '--'
  return `$${value.toFixed(1)}B`
}

function triggerBrowserDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function mapEntries(data: Record<string, number>): Array<{ key: string; value: number }> {
  return Object.entries(data).map(([key, value]) => ({ key, value }))
}

function useDebouncedValue<T>(value: T, delayMs: number): T {
  const [debounced, setDebounced] = useState(value)

  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delayMs)
    return () => window.clearTimeout(timer)
  }, [value, delayMs])

  return debounced
}

function ListProgressIndicator({ label, progress, compact = false }: { label: string; progress: number; compact?: boolean }) {
  return (
    <div className={cn('flex flex-col items-center gap-3 text-center', compact && 'items-stretch gap-1.5 text-left')}>
      <div className="flex min-w-0 items-center gap-2">
        <Loader2 className={cn(compact ? 'h-4 w-4' : 'h-8 w-8', 'animate-spin text-cyan-300')} aria-hidden="true" />
        <p className={cn(compact ? 'truncate text-xs' : 'text-sm font-medium', 'text-slate-100')}>{label}</p>
      </div>
      <div className="flex items-center gap-2">
        <div className={cn(compact ? 'w-40' : 'w-48', 'h-1.5 overflow-hidden rounded-full bg-slate-800/90')}>
          <div
            className="h-full rounded-full bg-gradient-to-r from-cyan-400 to-violet-400 transition-[width] duration-200 ease-out"
            style={{ width: `${Math.max(6, Math.min(100, progress))}%` }}
          />
        </div>
        {compact && <span className="text-[11px] tabular-nums text-slate-400">{Math.round(progress)}%</span>}
      </div>
      {!compact && <p className="text-[11px] tabular-nums text-slate-400">{Math.round(progress)}%</p>}
    </div>
  )
}

function Breakdown({ title, items, color }: { title: string; items: Array<{ key: string; value: number }>; color: string }) {
  const max = Math.max(...items.map((item) => item.value), 1)
  return (
    <div className="space-y-3 rounded-xl border border-border/60 bg-black/20 p-4">
      <h4 className="text-sm font-semibold text-foreground">{title}</h4>
      {items.map((item) => (
        <div key={item.key} className="grid grid-cols-[1.2fr_2fr_1fr] items-center gap-2 text-xs text-slate-200">
          <span className="capitalize text-slate-300">{item.key}</span>
          <div className="h-2 w-full overflow-hidden rounded-full bg-white/10">
            <div className="h-full rounded-full" style={{ width: `${(item.value / max) * 100}%`, background: color }} />
          </div>
          <strong className="text-right font-medium">{toMoney(item.value)}</strong>
        </div>
      ))}
    </div>
  )
}

function normalizeAngle(angle: number): number {
  let value = angle
  while (value > 180) value -= 360
  while (value < -180) value += 360
  return value
}

type LandShape = GeoJSON.Feature<GeoJSON.Geometry> | GeoJSON.FeatureCollection<GeoJSON.Geometry>

const DEFAULT_COMPANY_DISPLAY_LIMIT = 12
const COMPANY_DISPLAY_STEP = 12
const MAX_COMPANY_DISPLAY_LIMIT = 200
const SEARCH_COMPANY_LIMIT = 200

const STARTUP_POLL_INTERVAL_MS = 900
const INIT_RETRY_DELAY_MS = 1200
const STARTUP_PROGRESS_TICK_MS = 220
const STARTUP_EXIT_DELAY_MS = 120
const DEFAULT_LANGUAGE = 'en'
const ALL_INDUSTRIES = 'All Industries'
const ALL_RISK_LEVELS = 'All Risk Levels'
const DEFAULT_FILTERS: FilterState = {
  search: '',
  sector: ALL_INDUSTRIES,
  asset: 'All Sizes',
  fragilityMin: 0,
  confidenceMin: 0,
  riskLevel: ALL_RISK_LEVELS,
  sort: 'fragility_desc',
}
const DEFAULT_RISK_LEVELS = [ALL_RISK_LEVELS, 'Fragile', 'Warning', 'Stable']
const SORT_OPTIONS: Array<{ value: CompanySort; label: string }> = [
  { value: 'fragility_desc', label: 'Fragility high to low' },
  { value: 'fragility_asc', label: 'Fragility low to high' },
  { value: 'assets_desc', label: 'Assets high to low' },
  { value: 'assets_asc', label: 'Assets low to high' },
  { value: 'confidence_desc', label: 'Confidence high to low' },
  { value: 'confidence_asc', label: 'Confidence low to high' },
]
const DEFAULT_LANGUAGE_OPTIONS: LanguageOption[] = [
  { code: 'en', name: 'English' },
  { code: 'tr', name: 'Turkish' },
  { code: 'zh', name: 'Chinese' },
  { code: 'ar', name: 'Arabic' },
  { code: 'ru', name: 'Russian' },
  { code: 'de', name: 'German' },
  { code: 'es', name: 'Spanish' },
  { code: 'pt', name: 'Portuguese' },
]

const UI_COPY: Record<string, Record<string, string>> = {
  en: {
    monitor: 'Balance Sheet Risk Indicators',
    backendWarmup: 'Backend Warmup',
    startingServices: 'Starting Dashboard Services',
    preparingServices: 'Preparing dashboard services...',
    waitingBackend: 'Waiting for backend readiness',
    startupStep: 'Step',
    tagline: 'Research interface for country drilldown and company-level balance-sheet risk indicators.',
    darkMode: 'Dark terminal mode',
    language: 'Language',
    changeLanguage: 'Change language',
    launch: 'Open Indicator View',
    discover: 'Explore indicators',
    heroTitle: 'Explore balance-sheet risk indicators using historical financial data.',
    heroDescription: 'Start with the global surface, rotate the globe, click a market, narrow the company list, then open a model-generated explanation of available balance-sheet indicators. Scores are model outputs for research use only and are not investment recommendations, investment research, credit ratings, or real-time monitoring.',
    search: 'Search company or market',
    scan: 'Scan',
    dashboard: 'Global Indicator Dashboard',
    stream: 'Master company stream',
    streamDescription: 'Each row is a yearly company snapshot with modeled risk indicators, data-confidence depth, and a five-year sparkline.',
    company: 'Company',
    assets: 'Core assets',
    fragility: 'Fragility score, higher means higher modeled balance-sheet risk',
    confidence: 'Confidence',
    trend: '5Y trend',
    detail: 'Company Detail View',
    selectCompany: 'Select a company',
    reportButton: 'Download research output',
    reportGenerating: 'Generating research output',
    reportPreparing: 'Latest fiscal-year research output is generating. This can take about 2 minutes; the download will start automatically.',
    reportReady: 'Research output ready. Download started automatically.',
    reportError: 'Research output generation failed. Please try again.',
    reportDisclaimer: 'Research output only. Not investment research, a credit rating, or a recommendation.',
    sampleNote: 'Uses restored financial datasets where available; demo fallback data may appear when database data is unavailable.',
    companiesMonitored: 'Companies monitored',
    visibleScope: 'Across the visible market scope',
    highFragilityIn: 'High fragility in',
    thresholdAt: 'Score threshold at',
    andAbove: 'and above',
    averageSystemicConfidence: 'Average data confidence',
    modelCertainty: 'Data depth and peer coverage indicator',
    rotatableEarth: '3D rotatable earth',
    clickableMarkets: 'Clickable markets',
    neonTheme: 'Neon command theme',
    globeLabel: 'Interactive globe with clickable markets',
    globeHint: 'Drag to rotate, then click a marker to open market companies.',
    markets: 'Markets',
    allMarkets: 'All Markets',
    noRelatedCompanies: 'No related companies found.',
    year: 'Year',
    assetSize: 'Asset size',
    refreshingList: 'Refreshing list...',
    noCompaniesMatch: 'No companies match current filters.',
    allMarketsLower: 'All markets',
    showing: 'Showing',
    companies: 'companies',
    expand: 'Expand',
    clickRowHint: 'Click any row or market company to open the indicator explanation layer.',
    viewingYear: 'Viewing year',
    currentRiskIndex: 'Modeled Risk Index',
    confidenceLevel: 'Confidence level',
    leverage: 'Leverage',
    currentRatio: 'Current ratio',
    dataCoverageLimited: 'Data coverage is limited. Interpret this score with caution.',
    aiInsight: 'Model Explanation',
    loadingCompany: 'Loading selected company...',
    reasoningPlaceholder: 'The reasoning commentary appears here after you select a company.',
    timeSeries: 'Time-Series Analysis',
    trajectoryTitle: '10-year fragility trajectory vs leverage pressure',
    totalDebt: 'Total Debt',
    historyChart: 'History chart',
    debt: 'Debt',
    historicalPlayback: 'Historical playback',
    balanceBreakdown: 'Balance Sheet Breakdown',
    fundingTitle: 'Funding structure vs asset deployment',
    awaitingSelection: 'Awaiting company selection',
    balanceAssets: 'Assets',
    liabilities: 'Liabilities',
    equity: 'Equity',
    ledgerView: 'Ledger view',
    developmentNote: 'Note: This page may show demo fallback data when restored financial data is unavailable.',
    disclaimerNotice: 'For research and education only. This page is not financial advice, investment research, a credit rating, real-time monitoring, or a recommendation to buy, sell, or hold securities. Scores are model outputs based on available historical financial data and may be incomplete or inaccurate.',
    countryScope: 'Country Scope',
    chooseMarket: 'Choose a market',
    drawerHint: 'Rotate the globe and click a glowing market marker to reveal company list for that location.',
    searchMarketCompanies: 'Search companies in this market',
    loadingCompaniesFor: 'Loading companies for',
    selectedMarket: 'selected market',
    noCompaniesInMarket: 'No companies in this market for current filters.',
    allSizes: 'All Sizes',
    under75: 'Under $75B',
    between75And150: '$75B-$150B',
    over150: 'Over $150B',
    low: 'Low',
    high: 'High',
    solid: 'Solid',
    unknown: 'Unknown',
    otherAssets: 'Other assets',
    otherLiabilities: 'Other liabilities',
    otherEquity: 'Other equity',
    cash: 'Cash',
    receivables: 'Receivables',
    inventory: 'Inventory',
    ppe: 'PPE',
    intangibles: 'Intangibles',
    shortTermDebt: 'Short-term debt',
    longTermDebt: 'Long-term debt',
    payables: 'Payables',
    deferredItems: 'Deferred items',
    commonEquity: 'Common equity',
    retainedEarnings: 'Retained earnings',
  },
  tr: {
    monitor: 'Bilanço Risk Göstergeleri',
    backendWarmup: 'Backend Isınması',
    startingServices: 'Panel Servisleri Başlatılıyor',
    preparingServices: 'Panel servisleri hazırlanıyor...',
    waitingBackend: 'Backend hazır olma durumu bekleniyor',
    startupStep: 'Adım',
    tagline: 'Ülke incelemesi ve şirket düzeyi bilanço risk göstergeleri için araştırma arayüzü.',
    darkMode: 'Koyu terminal modu',
    language: 'Dil',
    changeLanguage: 'Dili değiştir',
    launch: 'Gösterge Görünümünü Aç',
    discover: 'Göstergeleri keşfet',
    heroTitle: 'Tarihsel finansal verilerle bilanço risk göstergelerini keşfedin.',
    heroDescription: 'Küresel görünümden başlayın, dünyayı döndürün, bir pazara tıklayın, şirket listesini daraltın ve mevcut bilanço göstergelerini açıklayan model çıktısını açın.',
    search: 'Şirket veya pazar ara',
    scan: 'Tara',
    dashboard: 'Küresel Gösterge Paneli',
    stream: 'Ana şirket akışı',
    streamDescription: 'Her satır modellenmiş risk göstergeleri, veri güven derinliği ve beş yıllık trend içeren yıllık şirket görünümüdür.',
    company: 'Şirket',
    assets: 'Temel varlıklar',
    fragility: 'Kırılganlık puanı; daha yüksek değer daha yüksek modellenmiş bilanço riskini gösterir',
    confidence: 'Güven',
    trend: '5Y trend',
    detail: 'Şirket Detay Görünümü',
    selectCompany: 'Bir şirket seçin',
    sampleNote: 'Mevcut olduğunda geri yüklenen finansal veri setleri kullanılır; veritabanı verisi yoksa demo yedek verisi görünebilir.',
    companiesMonitored: 'İzlenen şirketler',
    visibleScope: 'Görünen pazar kapsamında',
    highFragilityIn: 'Yüksek kırılganlık',
    thresholdAt: 'Puan eşiği',
    andAbove: 've üzeri',
    averageSystemicConfidence: 'Ortalama veri güveni',
    modelCertainty: 'Veri derinliği ve emsal kapsamı göstergesi',
    rotatableEarth: '3B döndürülebilir dünya',
    clickableMarkets: 'Tıklanabilir pazarlar',
    neonTheme: 'Neon komut teması',
    globeLabel: 'Tıklanabilir pazarları olan etkileşimli dünya',
    globeHint: 'Döndürmek için sürükleyin, pazar şirketlerini açmak için işaretçiye tıklayın.',
    markets: 'Pazarlar',
    allMarkets: 'Tüm Pazarlar',
    noRelatedCompanies: 'İlgili şirket bulunamadı.',
    year: 'Yıl',
    assetSize: 'Varlık büyüklüğü',
    refreshingList: 'Liste yenileniyor...',
    noCompaniesMatch: 'Mevcut filtrelerle eşleşen şirket yok.',
    allMarketsLower: 'Tüm pazarlar',
    showing: 'Gösterilen',
    companies: 'şirket',
    expand: 'Genişlet',
    clickRowHint: 'Gösterge açıklama katmanını açmak için bir satıra veya pazar şirketine tıklayın.',
    viewingYear: 'Görüntülenen yıl',
    currentRiskIndex: 'Modellenmiş Risk Endeksi',
    confidenceLevel: 'Güven düzeyi',
    leverage: 'Kaldıraç',
    currentRatio: 'Cari oran',
    dataCoverageLimited: 'Veri kapsamı sınırlı. Bu puanı dikkatle yorumlayın.',
    aiInsight: 'Model Açıklaması',
    loadingCompany: 'Seçilen şirket yükleniyor...',
    reasoningPlaceholder: 'Bir şirket seçtikten sonra açıklama burada görünür.',
    timeSeries: 'Zaman Serisi Analizi',
    trajectoryTitle: '10 yıllık kırılganlık eğilimi ve borç baskısı',
    totalDebt: 'Toplam Borç',
    historyChart: 'Geçmiş grafiği',
    debt: 'Borç',
    historicalPlayback: 'Geçmiş oynatma',
    balanceBreakdown: 'Bilanço Dağılımı',
    fundingTitle: 'Finansman yapısı ve varlık dağılımı',
    awaitingSelection: 'Şirket seçimi bekleniyor',
    balanceAssets: 'Varlıklar',
    liabilities: 'Yükümlülükler',
    equity: 'Özsermaye',
    ledgerView: 'Defter görünümü',
    developmentNote: 'Not: Bu sayfa, geri yüklenen finansal veri bulunmadığında demo yedek verisi gösterebilir.',
    countryScope: 'Ülke Kapsamı',
    chooseMarket: 'Bir pazar seçin',
    drawerHint: 'Dünyayı döndürün ve bu konumdaki şirket listesini görmek için parlayan pazar işaretçisine tıklayın.',
    searchMarketCompanies: 'Bu pazardaki şirketleri ara',
    loadingCompaniesFor: 'Şirketler yükleniyor:',
    selectedMarket: 'seçili pazar',
    noCompaniesInMarket: 'Bu pazarda mevcut filtrelere uygun şirket yok.',
    allSizes: 'Tüm Boyutlar',
    under75: '$75B Altı',
    between75And150: '$75B-$150B',
    over150: '$150B Üzeri',
    low: 'Düşük',
    high: 'Yüksek',
    solid: 'Sağlam',
    unknown: 'Bilinmiyor',
    otherAssets: 'Diğer varlıklar',
    otherLiabilities: 'Diğer yükümlülükler',
    otherEquity: 'Diğer özsermaye',
    cash: 'Nakit',
    receivables: 'Alacaklar',
    inventory: 'Stok',
    ppe: 'Maddi duran varlıklar',
    intangibles: 'Maddi olmayan varlıklar',
    shortTermDebt: 'Kısa vadeli borç',
    longTermDebt: 'Uzun vadeli borç',
    payables: 'Borçlar',
    deferredItems: 'Ertelenmiş kalemler',
    commonEquity: 'Adi özsermaye',
    retainedEarnings: 'Dağıtılmamış kârlar',
  },
  zh: {
    monitor: '资产负债表风险指标',
    backendWarmup: '后端预热',
    startingServices: '正在启动仪表盘服务',
    preparingServices: '正在准备仪表盘服务...',
    waitingBackend: '等待后端就绪',
    startupStep: '步骤',
    tagline: '用于国家下钻和公司级资产负债表风险指标的研究界面。',
    darkMode: '深色终端模式',
    language: '语言',
    changeLanguage: '切换语言',
    launch: '打开指标视图',
    discover: '探索指标',
    heroTitle: '使用历史财务数据探索资产负债表风险指标。',
    heroDescription: '从全球视图开始，旋转地球，点击市场，缩小公司列表，然后打开基于可用资产负债表指标的模型解释。',
    search: '搜索公司或市场',
    scan: '扫描',
    dashboard: '全球指标仪表盘',
    stream: '公司主列表',
    streamDescription: '每行是年度公司快照，包含模型化风险指标、数据置信深度和五年趋势。',
    company: '公司',
    assets: '核心资产',
    fragility: '脆弱性分数，数值越高表示模型化资产负债表风险越高',
    confidence: '置信度',
    trend: '5年趋势',
    detail: '公司详情视图',
    selectCompany: '选择公司',
    sampleNote: '可用时使用已恢复的财务数据集；数据库数据不可用时可能显示演示备用数据。',
    companiesMonitored: '监控公司',
    visibleScope: '在当前可见市场范围内',
    highFragilityIn: '高脆弱性年份',
    thresholdAt: '分数阈值为',
    andAbove: '及以上',
    averageSystemicConfidence: '平均数据置信度',
    modelCertainty: '数据深度和同业覆盖指标',
    rotatableEarth: '3D 可旋转地球',
    clickableMarkets: '可点击市场',
    neonTheme: '霓虹命令主题',
    globeLabel: '带可点击市场的交互式地球',
    globeHint: '拖动旋转，然后点击标记打开市场公司。',
    markets: '市场',
    allMarkets: '全部市场',
    noRelatedCompanies: '未找到相关公司。',
    year: '年份',
    assetSize: '资产规模',
    refreshingList: '正在刷新列表...',
    noCompaniesMatch: '没有公司匹配当前筛选条件。',
    allMarketsLower: '全部市场',
    showing: '显示',
    companies: '家公司',
    expand: '展开',
    clickRowHint: '点击任意行或市场公司以打开指标解释层。',
    viewingYear: '查看年份',
    currentRiskIndex: '模型化风险指数',
    confidenceLevel: '置信等级',
    leverage: '杠杆',
    currentRatio: '流动比率',
    dataCoverageLimited: '数据覆盖有限。请谨慎解读该分数。',
    aiInsight: '模型解释',
    loadingCompany: '正在加载所选公司...',
    reasoningPlaceholder: '选择公司后，推理说明会显示在这里。',
    timeSeries: '时间序列分析',
    trajectoryTitle: '10年脆弱性轨迹与杠杆压力',
    totalDebt: '总债务',
    historyChart: '历史图表',
    debt: '债务',
    historicalPlayback: '历史回放',
    balanceBreakdown: '资产负债表拆解',
    fundingTitle: '融资结构与资产部署',
    awaitingSelection: '等待选择公司',
    balanceAssets: '资产',
    liabilities: '负债',
    equity: '权益',
    ledgerView: '账簿视图',
    developmentNote: '注意：当已恢复的财务数据不可用时，此页面可能显示演示备用数据。',
    countryScope: '国家范围',
    chooseMarket: '选择市场',
    drawerHint: '旋转地球并点击发光市场标记以显示该位置的公司列表。',
    searchMarketCompanies: '搜索该市场公司',
    loadingCompaniesFor: '正在加载公司：',
    selectedMarket: '所选市场',
    noCompaniesInMarket: '此市场没有符合当前筛选条件的公司。',
    allSizes: '全部规模',
    under75: '低于 $75B',
    between75And150: '$75B-$150B',
    over150: '高于 $150B',
    low: '低',
    high: '高',
    solid: '稳健',
    unknown: '未知',
    otherAssets: '其他资产',
    otherLiabilities: '其他负债',
    otherEquity: '其他权益',
    cash: '现金',
    receivables: '应收账款',
    inventory: '存货',
    ppe: '固定资产',
    intangibles: '无形资产',
    shortTermDebt: '短期债务',
    longTermDebt: '长期债务',
    payables: '应付款',
    deferredItems: '递延项目',
    commonEquity: '普通股权益',
    retainedEarnings: '留存收益',
  },
  ar: {
    monitor: 'مؤشرات مخاطر الميزانية العمومية',
    tagline: 'واجهة بحث لاستعراض الدول ومؤشرات مخاطر الميزانية العمومية على مستوى الشركات.',
    darkMode: 'وضع الطرفية الداكن',
    language: 'اللغة',
    changeLanguage: 'تغيير اللغة',
    launch: 'فتح عرض المؤشرات',
    discover: 'استكشاف المؤشرات',
    heroTitle: 'استكشف مؤشرات مخاطر الميزانية العمومية باستخدام بيانات مالية تاريخية.',
    heroDescription: 'ابدأ من السطح العالمي، دوّر الكرة الأرضية، اختر سوقا، ثم افتح تفسيرا نموذجيا للمؤشرات المتاحة.',
    search: 'ابحث عن شركة أو سوق',
    scan: 'فحص',
    dashboard: 'لوحة المؤشرات العالمية',
    stream: 'تدفق الشركات الرئيسي',
    streamDescription: 'كل صف هو لقطة سنوية للشركة مع مؤشرات مخاطر نموذجية وعمق ثقة البيانات ومخطط اتجاه لخمس سنوات.',
    company: 'الشركة',
    assets: 'الأصول الأساسية',
    fragility: 'درجة الهشاشة، والقيمة الأعلى تعني مخاطر ميزانية عمومية نموذجية أعلى',
    confidence: 'الثقة',
    trend: 'اتجاه 5 سنوات',
    detail: 'عرض تفاصيل الشركة',
    selectCompany: 'اختر شركة',
  },
  ru: {
    monitor: 'Индикаторы риска баланса',
    tagline: 'Исследовательский интерфейс для анализа стран и индикаторов балансового риска компаний.',
    darkMode: 'Темный терминальный режим',
    language: 'Язык',
    changeLanguage: 'Изменить язык',
    launch: 'Открыть вид индикаторов',
    discover: 'Изучить индикаторы',
    heroTitle: 'Изучайте индикаторы балансового риска на исторических финансовых данных.',
    heroDescription: 'Начните с глобальной карты, поверните шар, выберите рынок и откройте модельное объяснение доступных балансовых индикаторов.',
    search: 'Поиск компании или рынка',
    scan: 'Сканировать',
    dashboard: 'Глобальная панель индикаторов',
    stream: 'Основной поток компаний',
    streamDescription: 'Каждая строка - годовой снимок компании с модельными индикаторами риска, глубиной уверенности данных и пятилетним трендом.',
    company: 'Компания',
    assets: 'Основные активы',
    fragility: 'Оценка хрупкости; более высокое значение означает более высокий модельный балансовый риск',
    confidence: 'Уверенность',
    trend: 'Тренд 5 лет',
    detail: 'Детали компании',
    selectCompany: 'Выберите компанию',
  },
  de: {
    monitor: 'Bilanz-Risikoindikatoren',
    tagline: 'Rechercheoberfläche für Länder-Drilldown und unternehmensbezogene Bilanz-Risikoindikatoren.',
    darkMode: 'Dunkler Terminalmodus',
    language: 'Sprache',
    changeLanguage: 'Sprache ändern',
    launch: 'Indikatoransicht öffnen',
    discover: 'Indikatoren erkunden',
    heroTitle: 'Bilanz-Risikoindikatoren mit historischen Finanzdaten erkunden.',
    heroDescription: 'Starten Sie global, drehen Sie den Globus, wählen Sie einen Markt und öffnen Sie eine modellgenerierte Erklärung der verfügbaren Bilanzindikatoren.',
    search: 'Unternehmen oder Markt suchen',
    scan: 'Scannen',
    dashboard: 'Globales Indikator-Dashboard',
    stream: 'Master-Unternehmensstrom',
    streamDescription: 'Jede Zeile ist ein jährlicher Unternehmens-Snapshot mit modellierten Risikoindikatoren, Datenkonfidenz und Fünfjahrestrend.',
    company: 'Unternehmen',
    assets: 'Kernassets',
    fragility: 'Fragilitätswert; höher bedeutet höheres modelliertes Bilanzrisiko',
    confidence: 'Konfidenz',
    trend: '5J-Trend',
    detail: 'Unternehmensdetails',
    selectCompany: 'Unternehmen auswählen',
  },
  es: {
    monitor: 'Indicadores de riesgo de balance',
    tagline: 'Interfaz de investigación para explorar países e indicadores de riesgo de balance por empresa.',
    darkMode: 'Modo terminal oscuro',
    language: 'Idioma',
    changeLanguage: 'Cambiar idioma',
    launch: 'Abrir vista de indicadores',
    discover: 'Explorar indicadores',
    heroTitle: 'Explore indicadores de riesgo de balance con datos financieros históricos.',
    heroDescription: 'Empiece en la superficie global, rote el globo, haga clic en un mercado y abra una explicación generada por modelo de los indicadores disponibles.',
    search: 'Buscar empresa o mercado',
    scan: 'Escanear',
    dashboard: 'Panel global de indicadores',
    stream: 'Flujo maestro de empresas',
    streamDescription: 'Cada fila es una instantánea anual con indicadores de riesgo modelados, profundidad de confianza de datos y tendencia de cinco años.',
    company: 'Empresa',
    assets: 'Activos clave',
    fragility: 'Puntuación de fragilidad; un valor más alto indica mayor riesgo de balance modelado',
    confidence: 'Confianza',
    trend: 'Tendencia 5A',
    detail: 'Vista Detallada de Empresa',
    selectCompany: 'Seleccione una empresa',
  },
  pt: {
    monitor: 'Indicadores de risco do balanço patrimonial',
    tagline: 'Interface de pesquisa para análise por país e indicadores de risco do balanço por empresa.',
    darkMode: 'Modo terminal escuro',
    language: 'Idioma',
    changeLanguage: 'Alterar idioma',
    launch: 'Abrir visão de indicadores',
    discover: 'Explorar indicadores',
    heroTitle: 'Explore indicadores de risco do balanço usando dados financeiros históricos.',
    heroDescription: 'Comece pela superfície global, gire o globo, clique em um mercado e abra uma explicação gerada por modelo dos indicadores disponíveis.',
    search: 'Buscar empresa ou mercado',
    scan: 'Analisar',
    dashboard: 'Painel global de indicadores',
    stream: 'Fluxo mestre de empresas',
    streamDescription: 'Cada linha é uma captura anual com indicadores de risco modelados, profundidade de confiança dos dados e tendência de cinco anos.',
    company: 'Empresa',
    assets: 'Ativos principais',
    fragility: 'Pontuação de fragilidade; valor mais alto indica maior risco modelado do balanço',
    confidence: 'Confiança',
    trend: 'Tendência 5A',
    detail: 'Visão Detalhada da Empresa',
    selectCompany: 'Selecione uma empresa',
  },
}

const SUPPLEMENTAL_UI_COPY: Record<string, Record<string, string>> = {
  ar: {
    backendWarmup: 'تهيئة الخادم الخلفي',
    startingServices: 'جار بدء خدمات لوحة المعلومات',
    preparingServices: 'جار تجهيز خدمات لوحة المعلومات...',
    waitingBackend: 'بانتظار جاهزية الخادم الخلفي',
    startupStep: 'الخطوة',
    sampleNote: 'تستخدم مجموعات بيانات مالية مستعادة عند توفرها؛ وقد تظهر بيانات تجريبية احتياطية عند عدم توفر بيانات قاعدة البيانات.',
    companiesMonitored: 'الشركات المتابعة',
    visibleScope: 'ضمن نطاق السوق المرئي',
    highFragilityIn: 'هشاشة مرتفعة في',
    thresholdAt: 'حد الدرجة عند',
    andAbove: 'وما فوق',
    averageSystemicConfidence: 'متوسط ثقة البيانات',
    modelCertainty: 'مؤشر عمق البيانات وتغطية النظراء',
    rotatableEarth: 'كرة أرضية ثلاثية الأبعاد قابلة للدوران',
    clickableMarkets: 'أسواق قابلة للنقر',
    neonTheme: 'سمة أوامر نيون',
    globeLabel: 'كرة أرضية تفاعلية بأسواق قابلة للنقر',
    globeHint: 'اسحب للتدوير، ثم انقر على علامة لفتح شركات السوق.',
    markets: 'الأسواق',
    allMarkets: 'كل الأسواق',
    noRelatedCompanies: 'لم يتم العثور على شركات ذات صلة.',
    year: 'السنة',
    assetSize: 'حجم الأصول',
    refreshingList: 'جار تحديث القائمة...',
    noCompaniesMatch: 'لا توجد شركات تطابق عوامل التصفية الحالية.',
    allMarketsLower: 'كل الأسواق',
    showing: 'عرض',
    companies: 'شركة',
    expand: 'توسيع',
    clickRowHint: 'انقر على أي صف أو شركة سوق لفتح طبقة تفسير المؤشرات.',
    viewingYear: 'سنة العرض',
    currentRiskIndex: 'مؤشر المخاطر النموذجي',
    confidenceLevel: 'مستوى الثقة',
    leverage: 'الرافعة المالية',
    currentRatio: 'نسبة التداول',
    dataCoverageLimited: 'تغطية البيانات محدودة. فسر هذه الدرجة بحذر.',
    aiInsight: 'تفسير النموذج',
    loadingCompany: 'جار تحميل الشركة المحددة...',
    reasoningPlaceholder: 'تظهر ملاحظات التفسير هنا بعد اختيار شركة.',
    timeSeries: 'تحليل السلاسل الزمنية',
    trajectoryTitle: 'مسار الهشاشة لعشر سنوات مقابل ضغط الرافعة',
    totalDebt: 'إجمالي الدين',
    historyChart: 'مخطط التاريخ',
    debt: 'الدين',
    historicalPlayback: 'تشغيل التاريخ',
    balanceBreakdown: 'تفصيل الميزانية العمومية',
    fundingTitle: 'هيكل التمويل مقابل توظيف الأصول',
    awaitingSelection: 'بانتظار اختيار شركة',
    balanceAssets: 'الأصول',
    liabilities: 'الالتزامات',
    equity: 'حقوق الملكية',
    ledgerView: 'عرض دفتر الأستاذ',
    developmentNote: 'ملاحظة: قد تعرض هذه الصفحة بيانات تجريبية احتياطية عند عدم توفر البيانات المالية المستعادة.',
    countryScope: 'نطاق الدولة',
    chooseMarket: 'اختر سوقا',
    drawerHint: 'دوّر الكرة الأرضية وانقر على علامة سوق مضيئة لكشف قائمة الشركات في ذلك الموقع.',
    searchMarketCompanies: 'ابحث عن شركات في هذا السوق',
    loadingCompaniesFor: 'جار تحميل الشركات لـ',
    selectedMarket: 'السوق المحدد',
    noCompaniesInMarket: 'لا توجد شركات في هذا السوق لعوامل التصفية الحالية.',
    allSizes: 'كل الأحجام',
    under75: 'أقل من $75B',
    between75And150: '$75B-$150B',
    over150: 'أكثر من $150B',
    low: 'منخفض',
    high: 'مرتفع',
    solid: 'متين',
    unknown: 'غير معروف',
    otherAssets: 'أصول أخرى',
    otherLiabilities: 'التزامات أخرى',
    otherEquity: 'حقوق ملكية أخرى',
    cash: 'نقد',
    receivables: 'ذمم مدينة',
    inventory: 'مخزون',
    ppe: 'ممتلكات ومعدات',
    intangibles: 'أصول غير ملموسة',
    shortTermDebt: 'دين قصير الأجل',
    longTermDebt: 'دين طويل الأجل',
    payables: 'ذمم دائنة',
    deferredItems: 'بنود مؤجلة',
    commonEquity: 'حقوق ملكية عادية',
    retainedEarnings: 'أرباح محتجزة',
  },
  ru: {
    backendWarmup: 'Прогрев backend',
    startingServices: 'Запуск сервисов панели',
    preparingServices: 'Подготовка сервисов панели...',
    waitingBackend: 'Ожидание готовности backend',
    startupStep: 'Шаг',
    sampleNote: 'Используются восстановленные финансовые наборы данных, когда они доступны; при отсутствии данных базы может отображаться демонстрационный резерв.',
    companiesMonitored: 'Отслеживаемые компании',
    visibleScope: 'В пределах видимой области рынка',
    highFragilityIn: 'Высокая хрупкость в',
    thresholdAt: 'Порог оценки',
    andAbove: 'и выше',
    averageSystemicConfidence: 'Средняя уверенность данных',
    modelCertainty: 'Индикатор глубины данных и покрытия аналогов',
    rotatableEarth: 'Вращаемый 3D-глобус',
    clickableMarkets: 'Интерактивные рынки',
    neonTheme: 'Неоновая командная тема',
    globeLabel: 'Интерактивный глобус с рынками',
    globeHint: 'Перетащите для вращения, затем нажмите маркер, чтобы открыть компании рынка.',
    markets: 'Рынки',
    allMarkets: 'Все рынки',
    noRelatedCompanies: 'Связанные компании не найдены.',
    year: 'Год',
    assetSize: 'Размер активов',
    refreshingList: 'Обновление списка...',
    noCompaniesMatch: 'Нет компаний, соответствующих текущим фильтрам.',
    allMarketsLower: 'Все рынки',
    showing: 'Показано',
    companies: 'компаний',
    expand: 'Развернуть',
    clickRowHint: 'Нажмите любую строку или компанию рынка, чтобы открыть слой объяснения индикаторов.',
    viewingYear: 'Год просмотра',
    currentRiskIndex: 'Модельный индекс риска',
    confidenceLevel: 'Уровень уверенности',
    leverage: 'Леверидж',
    currentRatio: 'Коэффициент текущей ликвидности',
    dataCoverageLimited: 'Покрытие данных ограничено. Интерпретируйте эту оценку осторожно.',
    aiInsight: 'Модельное объяснение',
    loadingCompany: 'Загрузка выбранной компании...',
    reasoningPlaceholder: 'Комментарий с объяснением появится здесь после выбора компании.',
    timeSeries: 'Анализ временного ряда',
    trajectoryTitle: '10-летняя траектория хрупкости и давления долга',
    totalDebt: 'Общий долг',
    historyChart: 'Исторический график',
    debt: 'Долг',
    historicalPlayback: 'Историческое воспроизведение',
    balanceBreakdown: 'Разбивка баланса',
    fundingTitle: 'Структура финансирования и размещение активов',
    awaitingSelection: 'Ожидается выбор компании',
    balanceAssets: 'Активы',
    liabilities: 'Обязательства',
    equity: 'Капитал',
    ledgerView: 'Вид реестра',
    developmentNote: 'Примечание: эта страница может показывать демонстрационный резерв, когда восстановленные финансовые данные недоступны.',
    countryScope: 'Охват страны',
    chooseMarket: 'Выберите рынок',
    drawerHint: 'Поверните глобус и нажмите светящийся маркер рынка, чтобы увидеть список компаний.',
    searchMarketCompanies: 'Поиск компаний на этом рынке',
    loadingCompaniesFor: 'Загрузка компаний для',
    selectedMarket: 'выбранный рынок',
    noCompaniesInMarket: 'На этом рынке нет компаний для текущих фильтров.',
    allSizes: 'Все размеры',
    under75: 'Менее $75B',
    between75And150: '$75B-$150B',
    over150: 'Более $150B',
    low: 'Низкий',
    high: 'Высокий',
    solid: 'Устойчивый',
    unknown: 'Неизвестно',
    otherAssets: 'Прочие активы',
    otherLiabilities: 'Прочие обязательства',
    otherEquity: 'Прочий капитал',
    cash: 'Денежные средства',
    receivables: 'Дебиторская задолженность',
    inventory: 'Запасы',
    ppe: 'Основные средства',
    intangibles: 'Нематериальные активы',
    shortTermDebt: 'Краткосрочный долг',
    longTermDebt: 'Долгосрочный долг',
    payables: 'Кредиторская задолженность',
    deferredItems: 'Отложенные статьи',
    commonEquity: 'Обыкновенный капитал',
    retainedEarnings: 'Нераспределенная прибыль',
  },
  de: {
    backendWarmup: 'Backend-Aufwärmung',
    startingServices: 'Dashboard-Dienste werden gestartet',
    preparingServices: 'Dashboard-Dienste werden vorbereitet...',
    waitingBackend: 'Warten auf Backend-Bereitschaft',
    startupStep: 'Schritt',
    sampleNote: 'Verwendet wiederhergestellte Finanzdatensätze, sofern verfügbar; Demo-Fallbackdaten können erscheinen, wenn Datenbankdaten nicht verfügbar sind.',
    companiesMonitored: 'Überwachte Unternehmen',
    visibleScope: 'Im sichtbaren Marktumfang',
    highFragilityIn: 'Hohe Fragilität in',
    thresholdAt: 'Schwellenwert bei',
    andAbove: 'und höher',
    averageSystemicConfidence: 'Durchschnittliche Datenkonfidenz',
    modelCertainty: 'Indikator für Datentiefe und Peer-Abdeckung',
    rotatableEarth: 'Drehbare 3D-Erde',
    clickableMarkets: 'Klickbare Märkte',
    neonTheme: 'Neon-Kommando-Theme',
    globeLabel: 'Interaktiver Globus mit klickbaren Märkten',
    globeHint: 'Zum Drehen ziehen, dann einen Marker anklicken, um Marktunternehmen zu öffnen.',
    markets: 'Märkte',
    allMarkets: 'Alle Märkte',
    noRelatedCompanies: 'Keine passenden Unternehmen gefunden.',
    year: 'Jahr',
    assetSize: 'Asset-Größe',
    refreshingList: 'Liste wird aktualisiert...',
    noCompaniesMatch: 'Keine Unternehmen entsprechen den aktuellen Filtern.',
    allMarketsLower: 'Alle Märkte',
    showing: 'Angezeigt',
    companies: 'Unternehmen',
    expand: 'Erweitern',
    clickRowHint: 'Klicken Sie eine Zeile oder ein Marktunternehmen an, um die Indikatorerklärung zu öffnen.',
    viewingYear: 'Angezeigtes Jahr',
    currentRiskIndex: 'Modellierter Risikoindex',
    confidenceLevel: 'Konfidenzniveau',
    leverage: 'Verschuldungsgrad',
    currentRatio: 'Current Ratio',
    dataCoverageLimited: 'Die Datenabdeckung ist begrenzt. Interpretieren Sie diese Bewertung vorsichtig.',
    aiInsight: 'Modellerklärung',
    loadingCompany: 'Ausgewähltes Unternehmen wird geladen...',
    reasoningPlaceholder: 'Die Begründung erscheint hier, nachdem Sie ein Unternehmen ausgewählt haben.',
    timeSeries: 'Zeitreihenanalyse',
    trajectoryTitle: '10-jährige Fragilitätstrajektorie vs. Verschuldungsdruck',
    totalDebt: 'Gesamtschuld',
    historyChart: 'Verlaufsdiagramm',
    debt: 'Schuld',
    historicalPlayback: 'Historische Wiedergabe',
    balanceBreakdown: 'Bilanzaufschlüsselung',
    fundingTitle: 'Finanzierungsstruktur vs. Asset-Einsatz',
    awaitingSelection: 'Warten auf Unternehmensauswahl',
    balanceAssets: 'Aktiva',
    liabilities: 'Verbindlichkeiten',
    equity: 'Eigenkapital',
    ledgerView: 'Kontenansicht',
    developmentNote: 'Hinweis: Diese Seite kann Demo-Fallbackdaten anzeigen, wenn wiederhergestellte Finanzdaten nicht verfügbar sind.',
    countryScope: 'Länderumfang',
    chooseMarket: 'Markt auswählen',
    drawerHint: 'Drehen Sie den Globus und klicken Sie einen leuchtenden Marktmarker, um die Unternehmensliste zu sehen.',
    searchMarketCompanies: 'Unternehmen in diesem Markt suchen',
    loadingCompaniesFor: 'Unternehmen werden geladen für',
    selectedMarket: 'ausgewählter Markt',
    noCompaniesInMarket: 'Keine Unternehmen in diesem Markt für die aktuellen Filter.',
    allSizes: 'Alle Größen',
    under75: 'Unter $75B',
    between75And150: '$75B-$150B',
    over150: 'Über $150B',
    low: 'Niedrig',
    high: 'Hoch',
    solid: 'Solide',
    unknown: 'Unbekannt',
    otherAssets: 'Sonstige Aktiva',
    otherLiabilities: 'Sonstige Verbindlichkeiten',
    otherEquity: 'Sonstiges Eigenkapital',
    cash: 'Barmittel',
    receivables: 'Forderungen',
    inventory: 'Vorräte',
    ppe: 'Sachanlagen',
    intangibles: 'Immaterielle Werte',
    shortTermDebt: 'Kurzfristige Schulden',
    longTermDebt: 'Langfristige Schulden',
    payables: 'Verbindlichkeiten aus Lieferungen',
    deferredItems: 'Abgegrenzte Posten',
    commonEquity: 'Stammkapital',
    retainedEarnings: 'Gewinnrücklagen',
  },
  es: {
    backendWarmup: 'Preparación del backend',
    startingServices: 'Iniciando servicios del panel',
    preparingServices: 'Preparando servicios del panel...',
    waitingBackend: 'Esperando disponibilidad del backend',
    startupStep: 'Paso',
    sampleNote: 'Usa conjuntos de datos financieros restaurados cuando están disponibles; pueden aparecer datos demo de respaldo cuando no hay datos de base disponibles.',
    companiesMonitored: 'Empresas monitoreadas',
    visibleScope: 'En el alcance visible del mercado',
    highFragilityIn: 'Alta fragilidad en',
    thresholdAt: 'Umbral de puntuación en',
    andAbove: 'y superior',
    averageSystemicConfidence: 'Confianza promedio de datos',
    modelCertainty: 'Indicador de profundidad de datos y cobertura de pares',
    rotatableEarth: 'Tierra 3D rotatoria',
    clickableMarkets: 'Mercados clicables',
    neonTheme: 'Tema de comando neón',
    globeLabel: 'Globo interactivo con mercados clicables',
    globeHint: 'Arrastre para rotar y haga clic en un marcador para abrir empresas del mercado.',
    markets: 'Mercados',
    allMarkets: 'Todos los mercados',
    noRelatedCompanies: 'No se encontraron empresas relacionadas.',
    year: 'Año',
    assetSize: 'Tamaño de activos',
    refreshingList: 'Actualizando lista...',
    noCompaniesMatch: 'No hay empresas que coincidan con los filtros actuales.',
    allMarketsLower: 'Todos los mercados',
    showing: 'Mostrando',
    companies: 'empresas',
    expand: 'Expandir',
    clickRowHint: 'Haga clic en cualquier fila o empresa del mercado para abrir la capa de explicación de indicadores.',
    viewingYear: 'Año visible',
    currentRiskIndex: 'Índice de riesgo modelado',
    confidenceLevel: 'Nivel de confianza',
    leverage: 'Apalancamiento',
    currentRatio: 'Ratio corriente',
    dataCoverageLimited: 'La cobertura de datos es limitada. Interprete esta puntuación con cautela.',
    aiInsight: 'Explicación del modelo',
    loadingCompany: 'Cargando empresa seleccionada...',
    reasoningPlaceholder: 'El comentario de razonamiento aparece aquí después de seleccionar una empresa.',
    timeSeries: 'Análisis de serie temporal',
    trajectoryTitle: 'Trayectoria de fragilidad de 10 años vs presión de apalancamiento',
    totalDebt: 'Deuda total',
    historyChart: 'Gráfico histórico',
    debt: 'Deuda',
    historicalPlayback: 'Reproducción histórica',
    balanceBreakdown: 'Desglose del balance',
    fundingTitle: 'Estructura de financiación vs despliegue de activos',
    awaitingSelection: 'Esperando selección de empresa',
    balanceAssets: 'Activos',
    liabilities: 'Pasivos',
    equity: 'Patrimonio',
    ledgerView: 'Vista de libro mayor',
    developmentNote: 'Nota: Esta página puede mostrar datos demo de respaldo cuando no hay datos financieros restaurados disponibles.',
    countryScope: 'Alcance de país',
    chooseMarket: 'Elija un mercado',
    drawerHint: 'Rote el globo y haga clic en un marcador luminoso para revelar la lista de empresas.',
    searchMarketCompanies: 'Buscar empresas en este mercado',
    loadingCompaniesFor: 'Cargando empresas para',
    selectedMarket: 'mercado seleccionado',
    noCompaniesInMarket: 'No hay empresas en este mercado para los filtros actuales.',
    allSizes: 'Todos los tamaños',
    under75: 'Menos de $75B',
    between75And150: '$75B-$150B',
    over150: 'Más de $150B',
    low: 'Bajo',
    high: 'Alto',
    solid: 'Sólido',
    unknown: 'Desconocido',
    otherAssets: 'Otros activos',
    otherLiabilities: 'Otros pasivos',
    otherEquity: 'Otro patrimonio',
    cash: 'Efectivo',
    receivables: 'Cuentas por cobrar',
    inventory: 'Inventario',
    ppe: 'Propiedad y equipo',
    intangibles: 'Intangibles',
    shortTermDebt: 'Deuda a corto plazo',
    longTermDebt: 'Deuda a largo plazo',
    payables: 'Cuentas por pagar',
    deferredItems: 'Partidas diferidas',
    commonEquity: 'Capital común',
    retainedEarnings: 'Ganancias retenidas',
  },
  pt: {
    backendWarmup: 'Aquecimento do backend',
    startingServices: 'Iniciando serviços do painel',
    preparingServices: 'Preparando serviços do painel...',
    waitingBackend: 'Aguardando prontidão do backend',
    startupStep: 'Etapa',
    sampleNote: 'Usa conjuntos de dados financeiros restaurados quando disponíveis; dados demo de fallback podem aparecer quando os dados do banco não estiverem disponíveis.',
    companiesMonitored: 'Empresas monitoradas',
    visibleScope: 'No escopo de mercado visível',
    highFragilityIn: 'Alta fragilidade em',
    thresholdAt: 'Limite de pontuação em',
    andAbove: 'e acima',
    averageSystemicConfidence: 'Confiança média dos dados',
    modelCertainty: 'Indicador de profundidade dos dados e cobertura de pares',
    rotatableEarth: 'Terra 3D giratória',
    clickableMarkets: 'Mercados clicáveis',
    neonTheme: 'Tema de comando neon',
    globeLabel: 'Globo interativo com mercados clicáveis',
    globeHint: 'Arraste para girar e clique em um marcador para abrir empresas do mercado.',
    markets: 'Mercados',
    allMarkets: 'Todos os mercados',
    noRelatedCompanies: 'Nenhuma empresa relacionada encontrada.',
    year: 'Ano',
    assetSize: 'Tamanho dos ativos',
    refreshingList: 'Atualizando lista...',
    noCompaniesMatch: 'Nenhuma empresa corresponde aos filtros atuais.',
    allMarketsLower: 'Todos os mercados',
    showing: 'Mostrando',
    companies: 'empresas',
    expand: 'Expandir',
    clickRowHint: 'Clique em qualquer linha ou empresa do mercado para abrir a camada de explicação de indicadores.',
    viewingYear: 'Ano exibido',
    currentRiskIndex: 'Índice de risco modelado',
    confidenceLevel: 'Nível de confiança',
    leverage: 'Alavancagem',
    currentRatio: 'Índice de liquidez corrente',
    dataCoverageLimited: 'A cobertura de dados é limitada. Interprete esta pontuação com cautela.',
    aiInsight: 'Explicação do modelo',
    loadingCompany: 'Carregando empresa selecionada...',
    reasoningPlaceholder: 'O comentário de raciocínio aparece aqui após selecionar uma empresa.',
    timeSeries: 'Análise de série temporal',
    trajectoryTitle: 'Trajetória de fragilidade de 10 anos vs pressão de alavancagem',
    totalDebt: 'Dívida total',
    historyChart: 'Gráfico histórico',
    debt: 'Dívida',
    historicalPlayback: 'Reprodução histórica',
    balanceBreakdown: 'Detalhamento do balanço',
    fundingTitle: 'Estrutura de financiamento vs alocação de ativos',
    awaitingSelection: 'Aguardando seleção de empresa',
    balanceAssets: 'Ativos',
    liabilities: 'Passivos',
    equity: 'Patrimônio',
    ledgerView: 'Visão de livro-razão',
    developmentNote: 'Nota: Esta página pode mostrar dados demo de fallback quando os dados financeiros restaurados não estiverem disponíveis.',
    countryScope: 'Escopo do país',
    chooseMarket: 'Escolha um mercado',
    drawerHint: 'Gire o globo e clique em um marcador de mercado brilhante para revelar a lista de empresas.',
    searchMarketCompanies: 'Buscar empresas neste mercado',
    loadingCompaniesFor: 'Carregando empresas para',
    selectedMarket: 'mercado selecionado',
    noCompaniesInMarket: 'Nenhuma empresa neste mercado para os filtros atuais.',
    allSizes: 'Todos os tamanhos',
    under75: 'Abaixo de $75B',
    between75And150: '$75B-$150B',
    over150: 'Acima de $150B',
    low: 'Baixo',
    high: 'Alto',
    solid: 'Sólido',
    unknown: 'Desconhecido',
    otherAssets: 'Outros ativos',
    otherLiabilities: 'Outros passivos',
    otherEquity: 'Outro patrimônio',
    cash: 'Caixa',
    receivables: 'Contas a receber',
    inventory: 'Estoque',
    ppe: 'Imobilizado',
    intangibles: 'Intangíveis',
    shortTermDebt: 'Dívida de curto prazo',
    longTermDebt: 'Dívida de longo prazo',
    payables: 'Contas a pagar',
    deferredItems: 'Itens diferidos',
    commonEquity: 'Capital comum',
    retainedEarnings: 'Lucros retidos',
  },
}

const MARKET_COUNTRY_CODES: Record<string, string> = {
  australia: 'AU',
  brazil: 'BR',
  canada: 'CA',
  china: 'CN',
  france: 'FR',
  germany: 'DE',
  hong_kong: 'HK',
  india: 'IN',
  italy: 'IT',
  japan: 'JP',
  mexico: 'MX',
  netherlands: 'NL',
  saudi_arabia: 'SA',
  singapore: 'SG',
  south_africa: 'ZA',
  south_korea: 'KR',
  spain: 'ES',
  switzerland: 'CH',
  turkey: 'TR',
  united_arab_emirates: 'AE',
  united_kingdom: 'GB',
  united_states: 'US',
}

function App() {
  const dustCanvasRef = useRef<HTMLCanvasElement | null>(null)
  const globeCanvasRef = useRef<HTMLCanvasElement | null>(null)
  const heroSearchRef = useRef<HTMLDivElement | null>(null)
  const filterSearchRef = useRef<HTMLDivElement | null>(null)
  const drawerRef = useRef<HTMLElement | null>(null)
  const detailSectionRef = useRef<HTMLElement | null>(null)
  const landShapeRef = useRef<LandShape | null>(null)
  const globeRotation = useRef(0)
  const globeTargetRotation = useRef<number | null>(null)
  const dragging = useRef(false)
  const lastX = useRef(0)
  const detailScrollRafRef = useRef<number | null>(null)

  const [booting, setBooting] = useState(true)
  const [loadingList, setLoadingList] = useState(false)
  const [listProgress, setListProgress] = useState(0)
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [loadingBalanceSheet, setLoadingBalanceSheet] = useState(false)
  const [reportDownloadState, setReportDownloadState] = useState<ReportDownloadState>('idle')
  const [reportDownloadMessage, setReportDownloadMessage] = useState('')
  const [error, setError] = useState('')
  const [startupStatus, setStartupStatus] = useState<StartupStatus | null>(null)
  const [startupProgress, setStartupProgress] = useState(5)

  const [year, setYear] = useState(2026)
  const [detailYear, setDetailYear] = useState(2026)
  const [filters, setFilters] = useState<FilterState>(DEFAULT_FILTERS)
  const [searchDraft, setSearchDraft] = useState('')

  const [markets, setMarkets] = useState<Market[]>([])
  const [kpis, setKpis] = useState<KpiSummary | null>(null)
  const [companies, setCompanies] = useState<CompanyListItem[]>([])
  const [companyDisplayLimit, setCompanyDisplayLimit] = useState(DEFAULT_COMPANY_DISPLAY_LIMIT)
  const [selectedCountryId, setSelectedCountryId] = useState<string | null>(null)
  const [selectedCompanyId, setSelectedCompanyId] = useState<string | null>(null)

  const [detail, setDetail] = useState<CompanyDetail | null>(null)
  const [insight, setInsight] = useState<CompanyInsight | null>(null)
  const [history, setHistory] = useState<HistoryPoint[]>([])
  const [balanceSheet, setBalanceSheet] = useState<CompanyBalanceSheet | null>(null)
  const [scoringTrends, setScoringTrends] = useState<CompanyScoringTrends | null>(null)
  const [peerConstellation, setPeerConstellation] = useState<PeerRiskConstellationResponse | null>(null)

  const [drawerOpen, setDrawerOpen] = useState(false)
  const [drawerSearch, setDrawerSearch] = useState('')
  const [drawerSubmittedSearch, setDrawerSubmittedSearch] = useState('')
  const [drawerAsset, setDrawerAsset] = useState('All Sizes')
  const [marketCompanies, setMarketCompanies] = useState<MarketCompanyItem[]>([])
  const [loadingMarketCompanies, setLoadingMarketCompanies] = useState(false)

  const [years, setYears] = useState<number[]>([])
  const [sectors, setSectors] = useState<string[]>([ALL_INDUSTRIES])
  const [assetBuckets, setAssetBuckets] = useState<string[]>([])
  const [riskLevels, setRiskLevels] = useState<string[]>(DEFAULT_RISK_LEVELS)
  const [languageOptions, setLanguageOptions] = useState<LanguageOption[]>(DEFAULT_LANGUAGE_OPTIONS)
  const [selectedLanguage, setSelectedLanguage] = useState(DEFAULT_LANGUAGE)
  const [globeTooltip, setGlobeTooltip] = useState('')
  const [hoveredHistoryIndex, setHoveredHistoryIndex] = useState<number | null>(null)
  const [searchDropdownOpen, setSearchDropdownOpen] = useState<'hero' | 'filter' | null>(null)
  const companyDataCacheRef = useRef<Record<string, CompanyCacheEntry>>({})
  const companyCacheLanguageRef = useRef(DEFAULT_LANGUAGE)
  const skipNextLanguageMetadataLoadRef = useRef(false)
  const skipNextKpisLoadRef = useRef(false)
  const skipNextCompaniesLoadRef = useRef(false)

  const debouncedFragilityMin = useDebouncedValue(filters.fragilityMin, 180)

  const selectedCountry = useMemo(
    () => markets.find((market) => market.id === selectedCountryId) ?? null,
    [markets, selectedCountryId],
  )

  const selectedCompanyListItem = useMemo(
    () => companies.find((company) => company.id === selectedCompanyId) ?? null,
    [companies, selectedCompanyId],
  )

  const copy = useMemo(
    () => ({
      ...UI_COPY.en,
      ...(SUPPLEMENTAL_UI_COPY[selectedLanguage] ?? {}),
      ...(UI_COPY[selectedLanguage] ?? {}),
    }),
    [selectedLanguage],
  )

  const countryDisplay = useMemo(() => {
    try {
      return new Intl.DisplayNames([selectedLanguage], { type: 'region' })
    } catch {
      return new Intl.DisplayNames(['en'], { type: 'region' })
    }
  }, [selectedLanguage])

  const marketName = useCallback((marketId: string, fallback: string): string => {
    const countryCode = MARKET_COUNTRY_CODES[marketId]
    return countryCode ? (countryDisplay.of(countryCode) ?? fallback) : fallback
  }, [countryDisplay])

  const companyCountryName = useCallback((company: Pick<CompanyListItem, 'countryId' | 'country'>): string => {
    return marketName(company.countryId, company.country)
  }, [marketName])

  const provisionalDetailFromListItem = useCallback((company: CompanyListItem): CompanyDetail => ({
    id: company.id,
    stockCode: company.stockCode,
    name: company.name,
    countryId: company.countryId,
    country: company.country,
    sector: company.sector,
    snapshot: company.snapshot,
    confidenceLevel: 'Unknown',
    riskLevel: company.riskLevel,
    riskState: company.riskState,
    fragilityScore: company.snapshot.fragilityScore ?? company.snapshot.fragility ?? 0,
    confidenceScore: company.snapshot.confidenceScore ?? company.snapshot.confidence ?? 0,
  }), [])

  const assetBucketLabel = useCallback((asset: string): string => {
    const labels: Record<string, string> = {
      'All Sizes': copy.allSizes,
      'Under $75B': copy.under75,
      '$75B-$150B': copy.between75And150,
      'Over $150B': copy.over150,
    }
    return labels[asset] ?? asset
  }, [copy])

  const knownLabel = useCallback((value?: string | null): string => {
    const labels: Record<string, string> = {
      low: copy.low,
      high: copy.high,
      solid: copy.solid,
      unknown: copy.unknown,
    }
    const key = (value ?? '').trim().toLowerCase()
    return labels[key] ?? (value ?? '--')
  }, [copy])

  const breakdownKeyLabel = useCallback((key: string): string => {
    const labels: Record<string, string> = {
      cash: copy.cash,
      receivables: copy.receivables,
      inventory: copy.inventory,
      ppe: copy.ppe,
      intangibles: copy.intangibles,
      otherAssets: copy.otherAssets,
      shortTermDebt: copy.shortTermDebt,
      longTermDebt: copy.longTermDebt,
      payables: copy.payables,
      deferredItems: copy.deferredItems,
      otherLiabilities: copy.otherLiabilities,
      commonEquity: copy.commonEquity,
      retainedEarnings: copy.retainedEarnings,
      otherEquity: copy.otherEquity,
    }
    return labels[key] ?? key
  }, [copy])

  const localizedBreakdownEntries = useCallback((data: Record<string, number>): Array<{ key: string; value: number }> => {
    return mapEntries(data).map((item) => ({ ...item, key: breakdownKeyLabel(item.key) }))
  }, [breakdownKeyLabel])

  const selectedYearHistory = useMemo(
    () => history.find((point) => point.year === detailYear) ?? history[history.length - 1],
    [history, detailYear],
  )

  const companySearchSuggestions = useMemo(() => {
    const terms = searchTerms(filters.search)
    if (!terms.length) return [] as CompanyListItem[]
    const matched = companies.filter((company) => {
      const haystack = normalizeSearchValue(
        `${company.name} ${stockCodeFromCompany(company)} ${companyCountryName(company)} ${company.sector}`,
      )
      return terms.every((term) => haystack.includes(term))
    })
    return matched
      .sort((a, b) => {
        const query = terms.join(' ')
        const aCode = normalizeSearchValue(stockCodeFromCompany(a))
        const bCode = normalizeSearchValue(stockCodeFromCompany(b))
        const aName = normalizeSearchValue(a.name)
        const bName = normalizeSearchValue(b.name)
        const rank = (code: string, name: string) => {
          if (code === query || name === query) return 0
          if (code.startsWith(query) || name.startsWith(query)) return 1
          if (terms.every((term) => name.split(' ').some((part) => part.startsWith(term)))) return 2
          return 3
        }
        return rank(aCode, aName) - rank(bCode, bName) || aName.localeCompare(bName)
      })
      .slice(0, SEARCH_COMPANY_LIMIT)
  }, [companies, filters.search, companyCountryName])

  const hasIndustryFilters = sectors.some((sector) => sector !== ALL_INDUSTRIES)

  useEffect(() => {
    if (!hasIndustryFilters && filters.sector !== DEFAULT_FILTERS.sector) {
      setFilters((prev) => ({ ...prev, sector: DEFAULT_FILTERS.sector }))
    }
  }, [filters.sector, hasIndustryFilters])

  const submittedSearch = filters.search.trim()
  const draftSearch = searchDraft.trim()
  const hasPendingSearchDraft = draftSearch !== submittedSearch
  const isSearchLoading = loadingList && Boolean(submittedSearch) && !hasPendingSearchDraft

  const submitSearch = useCallback(() => {
    const nextSearch = searchDraft.trim()
    if (filters.search !== nextSearch) {
      setLoadingList(true)
    }
    setFilters((prev) => (prev.search === nextSearch ? prev : { ...prev, search: nextSearch }))
    setSearchDropdownOpen(nextSearch ? (searchDropdownOpen ?? 'filter') : null)
  }, [filters.search, searchDraft, searchDropdownOpen])

  const updateSearchDraft = useCallback((value: string, source: 'hero' | 'filter') => {
    setSearchDraft(value)
    if (!value.trim() && filters.search) {
      setLoadingList(true)
      setFilters((prev) => ({ ...prev, search: '' }))
      setSearchDropdownOpen(null)
      return
    }
    setSearchDropdownOpen(source)
  }, [filters.search])

  const handleSearchKeyDown = useCallback((event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Enter') {
      event.preventDefault()
      submitSearch()
    }
  }, [submitSearch])

  const submitDrawerSearch = useCallback(() => {
    const nextSearch = drawerSearch.trim()
    if (drawerSubmittedSearch !== nextSearch) {
      setLoadingMarketCompanies(true)
      setMarketCompanies([])
    }
    setDrawerSubmittedSearch(nextSearch)
  }, [drawerSearch, drawerSubmittedSearch])

  const handleDrawerSearchKeyDown = useCallback((event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Enter') {
      event.preventDefault()
      submitDrawerSearch()
    }
  }, [submitDrawerSearch])

  const activeHistoryIndex = useMemo(() => {
    if (!history.length) return null
    if (hoveredHistoryIndex !== null && history[hoveredHistoryIndex]) return hoveredHistoryIndex
    const index = history.findIndex((point) => point.year === detailYear)
    if (index >= 0) return index
    return history.length - 1
  }, [history, hoveredHistoryIndex, detailYear])

  const clearMarketSelection = useCallback(() => {
    setSelectedCountryId(null)
    setDrawerOpen(false)
    setGlobeTooltip(copy.allMarkets)
    setMarketCompanies([])
    setLoadingMarketCompanies(false)
  }, [copy.allMarkets])

  const focusMarket = useCallback((market: Market) => {
    if (market.id === selectedCountryId) {
      clearMarketSelection()
      return
    }
    const target = normalizeAngle(-market.lon)
    const current = normalizeAngle(globeRotation.current)
    const diff = normalizeAngle(target - current)
    globeTargetRotation.current = current + diff
    setMarketCompanies([])
    setLoadingMarketCompanies(true)
    setSelectedCountryId(market.id)
    setDrawerOpen(true)
    setGlobeTooltip(marketName(market.id, market.name))
  }, [clearMarketSelection, marketName, selectedCountryId])

  const initialize = async (targetYear: number, language: string): Promise<boolean> => {
    setError('')
    try {
      const [data, marketList] = await Promise.all([
        fetchDashboardInitial(targetYear, language),
        fetchMarkets(language),
      ])
      const defaultCompanyId = data.defaultCompanyId
      setYear(targetYear)
      setDetailYear(targetYear)
      setKpis(data.kpis)
      setCompanies(data.companies)
      setSelectedCountryId(null)
      setSelectedCompanyId(defaultCompanyId)
      setDetail(null)
      setInsight(null)
      setHistory([])
      setBalanceSheet(null)
      setLoadingDetail(false)
      setLoadingBalanceSheet(false)
      setScoringTrends(null)
      setPeerConstellation(null)
      setYears(data.filters.years)
      setSectors(data.filters.sectors?.length ? [ALL_INDUSTRIES, ...data.filters.sectors.filter((sector) => sector !== ALL_INDUSTRIES)] : [ALL_INDUSTRIES])
      setAssetBuckets(data.filters.assetBuckets)
      setRiskLevels(data.filters.riskLevels?.length ? data.filters.riskLevels : DEFAULT_RISK_LEVELS)
      setLanguageOptions(data.filters.languages?.length ? data.filters.languages : DEFAULT_LANGUAGE_OPTIONS)
      setMarkets(marketList)
      companyDataCacheRef.current = {}
      companyCacheLanguageRef.current = language
      skipNextLanguageMetadataLoadRef.current = true
      skipNextKpisLoadRef.current = true
      skipNextCompaniesLoadRef.current = true
      return true
    } catch (initError) {
      console.error(initError)
      setError('Failed to load dashboard overview. Please ensure backend is running on 127.0.0.1:8000.')
      return false
    }
  }

  useEffect(() => {
    let disposed = false

    const bootstrap = async () => {
      setBooting(true)
      setStartupProgress(5)
      while (!disposed) {
        const ok = await initialize(2026, DEFAULT_LANGUAGE)
        if (ok) {
          if (!disposed) {
            setStartupProgress(100)
            setStartupStatus((prev) => prev ?? {
              state: 'ready',
              totalSteps: 1,
              completedSteps: 1,
              progress: 100,
              currentStep: 'Ready',
              message: 'Backend is ready.',
              ready: true,
            })
          }
          await new Promise((resolve) => window.setTimeout(resolve, STARTUP_EXIT_DELAY_MS))
          if (!disposed) {
            setBooting(false)
          }
          return
        }
        await new Promise((resolve) => window.setTimeout(resolve, INIT_RETRY_DELAY_MS))
      }
    }

    void bootstrap()

    return () => {
      disposed = true
    }
  }, [])

  useEffect(() => {
    if (booting) return
    if (companyCacheLanguageRef.current === selectedLanguage) return
    companyCacheLanguageRef.current = selectedLanguage
    companyDataCacheRef.current = {}
  }, [booting, selectedLanguage])

  useEffect(() => {
    if (booting) return
    if (skipNextLanguageMetadataLoadRef.current) {
      skipNextLanguageMetadataLoadRef.current = false
      return
    }
    const controller = new AbortController()
    const loadLanguageMetadata = async (): Promise<void> => {
      try {
        const [marketList, languages] = await Promise.all([
          fetchMarkets(selectedLanguage, controller.signal),
          fetchLanguages(controller.signal).catch(() => DEFAULT_LANGUAGE_OPTIONS),
        ])
        setMarkets(marketList)
        setLanguageOptions(languages.length ? languages : DEFAULT_LANGUAGE_OPTIONS)
      } catch (languageError) {
        if (languageError instanceof DOMException && languageError.name === 'AbortError') {
          return
        }
        console.error(languageError)
        setError('Unable to refresh language-aware metadata.')
      }
    }

    void loadLanguageMetadata()
    return () => controller.abort()
  }, [booting, selectedLanguage])

  useEffect(() => {
    if (!booting) return
    let disposed = false
    let timer: number | undefined

    const poll = async () => {
      const controller = new AbortController()
      try {
        const status = await fetchStartupStatus(controller.signal)
        if (!disposed && status) {
          setStartupStatus(status)
          setStartupProgress((prev) => Math.max(prev, Math.min(100, status.progress ?? prev)))
        }
      } catch {
        if (!disposed) {
          setStartupStatus({
            state: 'connecting',
            totalSteps: 1,
            completedSteps: 0,
            progress: 5,
            currentStep: 'Connecting',
            message: 'Connecting to backend service...',
            ready: false,
          })
        }
      } finally {
        if (!disposed) {
          timer = window.setTimeout(() => {
            void poll()
          }, STARTUP_POLL_INTERVAL_MS)
        }
      }
    }

    void poll()

    return () => {
      disposed = true
      if (timer !== undefined) {
        window.clearTimeout(timer)
      }
    }
  }, [booting])

  useEffect(() => {
    if (!booting) return
    const timer = window.setInterval(() => {
      setStartupProgress((prev) => {
        const serverProgress = startupStatus?.progress ?? 5
        const target = Math.max(prev, Math.min(100, serverProgress))
        const cap = startupStatus?.ready ? 100 : 92

        if (prev < target) {
          return Math.min(target, prev + Math.max(1, Math.ceil((target - prev) / 2)))
        }
        if (prev < cap) {
          return Math.min(cap, prev + 1)
        }
        return prev
      })
    }, STARTUP_PROGRESS_TICK_MS)

    return () => {
      window.clearInterval(timer)
    }
  }, [booting, startupStatus])

  useEffect(() => {
    const canvas = dustCanvasRef.current
    if (!canvas) return
    const context = canvas.getContext('2d')
    if (!context) return

    let rafId = 0
    const points = Array.from({ length: 140 }, () => ({
      x: Math.random(),
      y: Math.random(),
      vx: (Math.random() - 0.5) * 0.0005,
      vy: (Math.random() - 0.5) * 0.0005,
      radius: Math.random() * 1.6 + 0.2,
    }))

    const resize = () => {
      canvas.width = window.innerWidth
      canvas.height = window.innerHeight
    }

    const draw = () => {
      const w = canvas.width
      const h = canvas.height
      context.clearRect(0, 0, w, h)
      points.forEach((point) => {
        point.x += point.vx
        point.y += point.vy
        if (point.x < 0 || point.x > 1) point.vx *= -1
        if (point.y < 0 || point.y > 1) point.vy *= -1
        context.beginPath()
        context.fillStyle = 'rgba(132, 226, 255, 0.32)'
        context.arc(point.x * w, point.y * h, point.radius, 0, Math.PI * 2)
        context.fill()
      })
      rafId = requestAnimationFrame(draw)
    }

    resize()
    draw()
    window.addEventListener('resize', resize)
    return () => {
      cancelAnimationFrame(rafId)
      window.removeEventListener('resize', resize)
    }
  }, [])

  useEffect(() => {
    if (booting) return
    const canvas = globeCanvasRef.current
    if (!canvas) return
    const context = canvas.getContext('2d')
    if (!context) return

    let rafId = 0

    const resize = () => {
      const rect = canvas.getBoundingClientRect()
      canvas.width = Math.floor(rect.width * window.devicePixelRatio)
      canvas.height = Math.floor(rect.height * window.devicePixelRatio)
      context.setTransform(window.devicePixelRatio, 0, 0, window.devicePixelRatio, 0, 0)
    }

    void fetch('/land-110m.json')
      .then(async (response) => {
        if (!response.ok) throw new Error('failed to load land topology')
        return response.json()
      })
      .then((topology: { objects: { land: unknown } }) => {
        const land = feature(topology as never, topology.objects.land as never)
        if (land.type === 'Feature' || land.type === 'FeatureCollection') {
          landShapeRef.current = land as LandShape
        }
      })
      .catch(() => {
        landShapeRef.current = null
      })

    const draw = () => {
      const width = canvas.clientWidth
      const height = canvas.clientHeight
      const cx = width / 2
      const cy = height / 2
      const radius = Math.min(width, height) * 0.34
      const projection = geoOrthographic()
        .translate([cx, cy])
        .scale(radius)
        .rotate([globeRotation.current, -8, 0])
        .clipAngle(90)
      const path = geoPath(projection, context)
      const visibleCenter = projection.invert?.([cx, cy]) ?? null

      context.clearRect(0, 0, width, height)

      const gradient = context.createRadialGradient(cx - radius * 0.35, cy - radius * 0.6, radius * 0.2, cx, cy, radius)
      gradient.addColorStop(0, 'rgba(91,236,255,0.6)')
      gradient.addColorStop(1, 'rgba(31,59,109,0.84)')

      context.beginPath()
      path({ type: 'Sphere' })
      context.fillStyle = gradient
      context.fill()

      context.beginPath()
      path({ type: 'Sphere' })
      context.strokeStyle = 'rgba(112,192,255,0.35)'
      context.lineWidth = 1.2
      context.stroke()

      context.strokeStyle = 'rgba(112,192,255,0.3)'
      context.lineWidth = 0.8
      context.beginPath()
      path(geoGraticule10())
      context.stroke()

      if (landShapeRef.current) {
        context.beginPath()
        path(landShapeRef.current)
        context.fillStyle = 'rgba(34, 102, 70, 0.65)'
        context.fill()
        context.strokeStyle = 'rgba(140, 255, 190, 0.16)'
        context.lineWidth = 0.5
        context.stroke()
      }

      markets.forEach((market) => {
        if (visibleCenter && geoDistance(visibleCenter, [market.lon, market.lat]) > Math.PI / 2) {
          return
        }
        const point = projection([market.lon, market.lat])
        if (!point) return
        context.beginPath()
        context.fillStyle = selectedCountryId === market.id ? 'rgba(255,180,80,0.95)' : 'rgba(125,239,255,0.95)'
        context.arc(point[0], point[1], selectedCountryId === market.id ? 6 : 4.5, 0, Math.PI * 2)
        context.fill()
      })

      if (!dragging.current && globeTargetRotation.current !== null) {
        const target = globeTargetRotation.current
        const diff = normalizeAngle(target - globeRotation.current)
        if (Math.abs(diff) < 0.002) {
          globeRotation.current = target
          globeTargetRotation.current = null
        } else {
          globeRotation.current += diff * 0.08
        }
      } else if (!dragging.current && !drawerOpen) {
        globeRotation.current += 0.08
      }
      rafId = requestAnimationFrame(draw)
    }

    const onPointerDown = (event: PointerEvent) => {
      dragging.current = true
      globeTargetRotation.current = null
      lastX.current = event.clientX
    }

    const onPointerMove = (event: PointerEvent) => {
      if (!dragging.current) return
      const diff = event.clientX - lastX.current
      globeRotation.current += diff * 0.35
      lastX.current = event.clientX
    }

    const onPointerUp = () => {
      dragging.current = false
    }

    const onClick = (event: MouseEvent) => {
      const rect = canvas.getBoundingClientRect()
      const x = event.clientX - rect.left
      const y = event.clientY - rect.top
      const cx = rect.width / 2
      const cy = rect.height / 2
      const radius = Math.min(rect.width, rect.height) * 0.34
      const projection = geoOrthographic()
        .translate([cx, cy])
        .scale(radius)
        .rotate([globeRotation.current, -8, 0])
        .clipAngle(90)
      const visibleCenter = projection.invert?.([cx, cy]) ?? null

      let nearestMarket: Market | null = null
      let nearestDist = Number.POSITIVE_INFINITY
      for (const market of markets) {
        if (visibleCenter && geoDistance(visibleCenter, [market.lon, market.lat]) > Math.PI / 2) {
          continue
        }
        const point = projection([market.lon, market.lat])
        if (!point) continue
        const px = point[0]
        const py = point[1]
        const dist = Math.hypot(x - px, y - py)
        if (dist < nearestDist) {
          nearestDist = dist
          nearestMarket = market
        }
      }
      if (nearestMarket && nearestDist < 16) {
        focusMarket(nearestMarket)
      }
    }

    resize()
    draw()
    window.addEventListener('resize', resize)
    canvas.addEventListener('pointerdown', onPointerDown)
    window.addEventListener('pointermove', onPointerMove)
    window.addEventListener('pointerup', onPointerUp)
    canvas.addEventListener('click', onClick)
    return () => {
      cancelAnimationFrame(rafId)
      window.removeEventListener('resize', resize)
      canvas.removeEventListener('pointerdown', onPointerDown)
      window.removeEventListener('pointermove', onPointerMove)
      window.removeEventListener('pointerup', onPointerUp)
      canvas.removeEventListener('click', onClick)
    }
  }, [booting, markets, selectedCountryId, drawerOpen, focusMarket])

  useEffect(() => {
    if (booting) return
    if (skipNextKpisLoadRef.current) {
      skipNextKpisLoadRef.current = false
      return
    }
    const controller = new AbortController()
    const loadKpis = async (): Promise<void> => {
      setError('')
      try {
        const nextKpis = await fetchKpis({
          year,
          search: '',
          sector: filters.sector,
          asset: filters.asset,
          fragilityMin: debouncedFragilityMin,
          confidenceMin: filters.confidenceMin,
          riskLevel: filters.riskLevel,
          countryId: selectedCountryId,
          language: selectedLanguage,
          signal: controller.signal,
        })
        setKpis(nextKpis)
      } catch (listError) {
        if (listError instanceof DOMException && listError.name === 'AbortError') {
          return
        }
        console.error(listError)
        setError('Unable to refresh KPI data from backend API.')
      }
    }

    void loadKpis()
    return () => controller.abort()
  }, [booting, year, filters.sector, filters.asset, debouncedFragilityMin, filters.confidenceMin, filters.riskLevel, selectedCountryId, selectedLanguage])

  useEffect(() => {
    if (booting) return
    if (skipNextCompaniesLoadRef.current) {
      skipNextCompaniesLoadRef.current = false
      return
    }
    const controller = new AbortController()
    const loadCompanies = async (): Promise<void> => {
      setLoadingList(true)
      setListProgress(8)
      setError('')
      try {
        const nextCompanies = await fetchCompanies({
          year,
          search: filters.search,
          sector: filters.sector,
          asset: filters.asset,
          fragilityMin: debouncedFragilityMin,
          confidenceMin: filters.confidenceMin,
          riskLevel: filters.riskLevel,
          countryId: selectedCountryId,
          sort: filters.sort,
          limit: filters.search.trim() ? SEARCH_COMPANY_LIMIT : companyDisplayLimit,
          language: selectedLanguage,
          signal: controller.signal,
        })
        setCompanies(nextCompanies)
        setListProgress(100)
        await new Promise((resolve) => window.setTimeout(resolve, 180))
      } catch (listError) {
        if (listError instanceof DOMException && listError.name === 'AbortError') {
          return
        }
        console.error(listError)
        setError('Unable to refresh company list from backend API.')
      } finally {
        setLoadingList(false)
      }
    }

    void loadCompanies()
    return () => controller.abort()
  }, [booting, year, filters.search, filters.sector, filters.asset, debouncedFragilityMin, filters.confidenceMin, filters.riskLevel, filters.sort, selectedCountryId, companyDisplayLimit, selectedLanguage])

  useEffect(() => {
    if (!loadingList) return
    const timer = window.setInterval(() => {
      setListProgress((current) => {
        if (current >= 94) return current
        const remaining = 94 - current
        return Math.min(94, current + Math.max(0.8, remaining * 0.08))
      })
    }, 180)
    return () => window.clearInterval(timer)
  }, [loadingList])

  useEffect(() => {
    setCompanyDisplayLimit(DEFAULT_COMPANY_DISPLAY_LIMIT)
  }, [year, filters.search, filters.sector, filters.asset, debouncedFragilityMin, filters.confidenceMin, filters.riskLevel, filters.sort, selectedCountryId, selectedLanguage])

  useEffect(() => {
    if (!companies.length) {
      setSelectedCompanyId(null)
      return
    }
    if (!selectedCompanyId || !companies.some((company) => company.id === selectedCompanyId)) {
      setSelectedCompanyId(companies[0].id)
    }
  }, [companies, selectedCompanyId])

  useEffect(() => {
    if (!selectedCompanyId || booting) return
    const controller = new AbortController()
    let scoringTimer: number | null = null
    let peerTimer: number | null = null
    const companyId = selectedCompanyId
    const historyUpperYear = years.length ? Math.max(...years) : detailYear

    const updateCachedYearBundle = (updates: Partial<CompanyYearBundle>) => {
      const existing = companyDataCacheRef.current[companyId]
      const existingYear = existing?.byYear[detailYear]
      if (!existing || !existingYear) return
      companyDataCacheRef.current[companyId] = {
        ...existing,
        byYear: {
          ...existing.byYear,
          [detailYear]: {
            ...existingYear,
            ...updates,
          },
        },
      }
    }

    const scheduleScoringTrends = (cached?: CompanyCacheEntry) => {
      if (cached?.scoringTrends !== undefined) {
        setScoringTrends(cached.scoringTrends ?? null)
        return
      }
      scoringTimer = window.setTimeout(() => {
        void fetchCompanyScoringTrends(companyId, controller.signal)
          .then((nextTrends) => {
            if (controller.signal.aborted) return
            const existing = companyDataCacheRef.current[companyId]
            if (existing) {
              companyDataCacheRef.current[companyId] = {
                ...existing,
                scoringTrends: nextTrends,
              }
            }
            setScoringTrends(nextTrends)
          })
          .catch((trendError) => {
            if (trendError instanceof DOMException && trendError.name === 'AbortError') return
            if (!controller.signal.aborted) setScoringTrends(null)
          })
      }, 350)
    }

    const schedulePeerConstellation = (cached?: CompanyCacheEntry) => {
      if (cached?.peerConstellation !== undefined) {
        setPeerConstellation(cached.peerConstellation ?? null)
        return
      }
      peerTimer = window.setTimeout(() => {
        void fetchPeerRiskConstellation(companyId, controller.signal)
          .then((nextConstellation) => {
            if (controller.signal.aborted) return
            const existing = companyDataCacheRef.current[companyId]
            if (existing) {
              companyDataCacheRef.current[companyId] = {
                ...existing,
                peerConstellation: nextConstellation,
              }
            }
            setPeerConstellation(nextConstellation)
          })
          .catch((constellationError) => {
            if (constellationError instanceof DOMException && constellationError.name === 'AbortError') return
            if (!controller.signal.aborted) setPeerConstellation(null)
          })
      }, 900)
    }

    const loadBalanceSheet = async (): Promise<void> => {
      setLoadingBalanceSheet(true)
      try {
        const nextBalanceSheet = await fetchCompanyBalanceSheet({
          companyId,
          year: detailYear,
          language: selectedLanguage,
          signal: controller.signal,
        })
        if (controller.signal.aborted) return
        updateCachedYearBundle({ balanceSheet: nextBalanceSheet })
        setBalanceSheet(nextBalanceSheet)
      } catch (balanceError) {
        if (balanceError instanceof DOMException && balanceError.name === 'AbortError') {
          return
        }
        console.error(balanceError)
      } finally {
        if (!controller.signal.aborted) {
          setLoadingBalanceSheet(false)
        }
      }
    }

    const loadCompanyCurrentYear = async (): Promise<void> => {
      setLoadingDetail(true)
      setError('')
      setPeerConstellation(null)
      setScoringTrends(null)
      try {
        const cached = companyDataCacheRef.current[companyId]
        const cachedBundle = cached?.byYear[detailYear]
        if (cachedBundle) {
          setHistory(cached.history)
          setDetail(cachedBundle.detail)
          setInsight(cachedBundle.insight)
          setBalanceSheet(cachedBundle.balanceSheet ?? null)
          setLoadingDetail(false)
          if (cachedBundle.balanceSheet) {
            setLoadingBalanceSheet(false)
          } else {
            void loadBalanceSheet()
          }
          scheduleScoringTrends(cached)
          schedulePeerConstellation(cached)
          return
        }

        setInsight(null)
        setHistory([])
        setBalanceSheet(null)
        setLoadingBalanceSheet(true)
        setDetail(selectedCompanyListItem ? provisionalDetailFromListItem(selectedCompanyListItem) : null)

        const [nextDetail, nextInsight, nextHistory] = await Promise.all([
          fetchCompanyDetail({
            companyId,
            year: detailYear,
            language: selectedLanguage,
            signal: controller.signal,
          }),
          fetchCompanyInsight({
            companyId,
            year: detailYear,
            language: selectedLanguage,
            signal: controller.signal,
          }),
          fetchCompanyHistory({
            companyId,
            fromYear: 2017,
            toYear: historyUpperYear,
            language: selectedLanguage,
            signal: controller.signal,
          }),
        ])
        if (controller.signal.aborted) return

        const previous = companyDataCacheRef.current[companyId]
        const mergedByYear = {
          ...(previous?.byYear ?? {}),
          [detailYear]: {
            detail: nextDetail,
            insight: nextInsight,
            balanceSheet: previous?.byYear?.[detailYear]?.balanceSheet ?? null,
          },
        }
        const mergedHistory = previous?.history && previous.history.length >= nextHistory.length
          ? previous.history
          : nextHistory

        companyDataCacheRef.current[companyId] = {
          byYear: mergedByYear,
          history: mergedHistory,
          scoringTrends: previous?.scoringTrends,
          peerConstellation: previous?.peerConstellation,
        }

        setHistory(mergedHistory)
        setDetail(nextDetail)
        setInsight(nextInsight)
        setLoadingDetail(false)
        void loadBalanceSheet()
        scheduleScoringTrends(previous)
        schedulePeerConstellation(previous)
      } catch (detailError) {
        if (detailError instanceof DOMException && detailError.name === 'AbortError') {
          return
        }
        console.error(detailError)
        setError('Unable to load selected company details.')
        setLoadingBalanceSheet(false)
      } finally {
        if (!controller.signal.aborted) {
          setLoadingDetail(false)
        }
      }
    }

    void loadCompanyCurrentYear()
    return () => {
      if (scoringTimer !== null) window.clearTimeout(scoringTimer)
      if (peerTimer !== null) window.clearTimeout(peerTimer)
      controller.abort()
    }
  }, [selectedCompanyId, booting, detailYear, years, selectedLanguage, selectedCompanyListItem, provisionalDetailFromListItem])

  useEffect(() => {
    if (!selectedCountryId || !drawerOpen) return
    const controller = new AbortController()
    const loadMarketCompanies = async (): Promise<void> => {
      setLoadingMarketCompanies(true)
      try {
        const list = await fetchMarketCompanies({
          marketId: selectedCountryId,
          year,
          search: drawerSubmittedSearch,
          sector: 'All Industries',
          asset: drawerAsset,
          language: selectedLanguage,
          signal: controller.signal,
        })
        setMarketCompanies(list)
      } catch (drawerError) {
        if (drawerError instanceof DOMException && drawerError.name === 'AbortError') {
          return
        }
        console.error(drawerError)
      } finally {
        setLoadingMarketCompanies(false)
      }
    }

    void loadMarketCompanies()
    return () => controller.abort()
  }, [selectedCountryId, drawerOpen, drawerSubmittedSearch, drawerAsset, year, selectedLanguage])

  useEffect(() => {
    if (!drawerOpen) return
    const handlePointerDown = (event: PointerEvent) => {
      const target = event.target as HTMLElement | null
      if (!target) return
      if (drawerRef.current?.contains(target)) return
      if (target.closest('[data-country-switch="true"]')) return
      if (globeCanvasRef.current?.contains(target)) return
      setDrawerOpen(false)
    }

    window.addEventListener('pointerdown', handlePointerDown)
    return () => {
      window.removeEventListener('pointerdown', handlePointerDown)
    }
  }, [drawerOpen])

  useEffect(() => {
    if (!searchDropdownOpen) return
    const handlePointerDown = (event: PointerEvent) => {
      const target = event.target as Node | null
      if (!target) return
      if (heroSearchRef.current?.contains(target)) return
      if (filterSearchRef.current?.contains(target)) return
      setSearchDropdownOpen(null)
    }

    window.addEventListener('pointerdown', handlePointerDown)
    return () => {
      window.removeEventListener('pointerdown', handlePointerDown)
    }
  }, [searchDropdownOpen])

  const scrollToDetailSection = () => {
    const target = detailSectionRef.current
    if (!target) return

    const prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const easeInOutCubic = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - ((-2 * t + 2) ** 3) / 2)

    if (detailScrollRafRef.current !== null) {
      window.cancelAnimationFrame(detailScrollRafRef.current)
      detailScrollRafRef.current = null
    }

    const resolveTargetY = () => {
      const currentTarget = detailSectionRef.current
      if (!currentTarget) return window.scrollY
      return Math.max(0, currentTarget.getBoundingClientRect().top + window.scrollY - 12)
    }

    const animateScroll = (durationMs: number) => {
      const fromY = window.scrollY
      if (prefersReducedMotion || durationMs <= 0) {
        window.scrollTo({ top: resolveTargetY(), behavior: 'auto' })
        return
      }

      const start = performance.now()
      const tick = (now: number) => {
        const elapsed = now - start
        const progress = Math.min(1, elapsed / durationMs)
        const eased = easeInOutCubic(progress)
        const dynamicTargetY = resolveTargetY()
        const nextY = fromY + (dynamicTargetY - fromY) * eased
        window.scrollTo({ top: nextY, behavior: 'auto' })
        if (progress < 1) {
          detailScrollRafRef.current = window.requestAnimationFrame(tick)
        } else {
          window.scrollTo({ top: resolveTargetY(), behavior: 'auto' })
          detailScrollRafRef.current = null
        }
      }

      detailScrollRafRef.current = window.requestAnimationFrame(tick)
    }

    requestAnimationFrame(() => {
      animateScroll(450)
    })
  }

  const clearReportDownloadNotice = () => {
    if (reportDownloadState === 'generating') return
    setReportDownloadState('idle')
    setReportDownloadMessage('')
  }

  const handleDownloadLatestReport = async () => {
    if (!selectedCompanyId || reportDownloadState === 'generating') return
    setReportDownloadState('generating')
    setReportDownloadMessage(copy.reportPreparing)
    setError('')

    try {
      const result = await downloadLatestCompanyReport({ companyId: selectedCompanyId })
      triggerBrowserDownload(result.blob, result.filename)
      const fiscalYearText = result.fiscalYear ? ` ${copy.year} ${result.fiscalYear}.` : ''
      setReportDownloadState('complete')
      setReportDownloadMessage(`${copy.reportReady}${fiscalYearText}`)
    } catch (reportError) {
      console.error(reportError)
      setReportDownloadState('error')
      setReportDownloadMessage(reportError instanceof Error ? reportError.message : copy.reportError)
      setError('Unable to download company report.')
    }
  }

  const selectSearchSuggestion = (company: CompanyListItem) => {
    clearReportDownloadNotice()
    setSearchDraft(company.name)
    setFilters((prev) => ({ ...prev, search: company.name }))
    setSelectedCompanyId(company.id)
    setSearchDropdownOpen(null)
    scrollToDetailSection()
  }

  const historyPoints = useMemo(() => {
    if (!history.length) return ''
    const left = 64
    const right = 64
    const top = 24
    const bottom = 34
    const width = 900 - left - right
    const height = 320 - top - bottom
    return history
      .map((point, index) => {
        const x = history.length === 1 ? left + width / 2 : left + (index / (history.length - 1)) * width
        const y = top + (1 - Math.max(0, Math.min(100, point.fragility)) / 100) * height
        return `${x},${y}`
      })
      .join(' ')
  }, [history])

  const debtRange = useMemo(() => {
    if (!history.length) {
      return { min: 0, max: 1 }
    }
    const values = history.map((point) => point.totalDebt)
    const min = Math.min(...values)
    const max = Math.max(...values)
    if (Math.abs(max - min) < 0.001) {
      return { min: Math.max(0, min - 0.5), max: max + 0.5 }
    }
    const pad = (max - min) * 0.1
    return { min: Math.max(0, min - pad), max: max + pad }
  }, [history])

  const debtLinePoints = useMemo(() => {
    if (!history.length) return ''
    const left = 64
    const right = 64
    const top = 24
    const bottom = 34
    const width = 900 - left - right
    const height = 320 - top - bottom
    const span = Math.max(0.001, debtRange.max - debtRange.min)
    return history
      .map((point, index) => {
        const x = history.length === 1 ? left + width / 2 : left + (index / (history.length - 1)) * width
        const ratio = (point.totalDebt - debtRange.min) / span
        const y = top + (1 - Math.max(0, Math.min(1, ratio))) * height
        return `${x},${y}`
      })
      .join(' ')
  }, [history, debtRange])

  const activeHistoryPoint = useMemo(() => {
    if (activeHistoryIndex === null) return null
    return history[activeHistoryIndex] ?? null
  }, [activeHistoryIndex, history])

  const activeHistoryX = useMemo(() => {
    if (activeHistoryIndex === null || !history.length) return 40
    const left = 64
    const right = 64
    const width = 900 - left - right
    return history.length === 1 ? left + width / 2 : left + (activeHistoryIndex / (history.length - 1)) * width
  }, [activeHistoryIndex, history])

  const activeFragilityY = useMemo(() => {
    if (!activeHistoryPoint) return 260
    const top = 24
    const bottom = 34
    const height = 320 - top - bottom
    return top + (1 - Math.max(0, Math.min(100, activeHistoryPoint.fragility)) / 100) * height
  }, [activeHistoryPoint])

  const activeDebtY = useMemo(() => {
    if (!activeHistoryPoint) return 260
    const top = 24
    const bottom = 34
    const height = 320 - top - bottom
    const span = Math.max(0.001, debtRange.max - debtRange.min)
    const ratio = (activeHistoryPoint.totalDebt - debtRange.min) / span
    return top + (1 - Math.max(0, Math.min(1, ratio))) * height
  }, [activeHistoryPoint, debtRange])

  const fragilityTicks = useMemo(() => [0, 20, 40, 60, 80, 100], [])

  const debtTicks = useMemo(() => {
    const steps = 5
    const values: number[] = []
    for (let i = 0; i <= steps; i += 1) {
      values.push(debtRange.min + ((debtRange.max - debtRange.min) * i) / steps)
    }
    return values
  }, [debtRange])

  const canExpandCompanies = !filters.search.trim() && companies.length >= companyDisplayLimit && companyDisplayLimit < MAX_COMPANY_DISPLAY_LIMIT

  const activeFilterCount = [
    hasIndustryFilters && filters.sector !== DEFAULT_FILTERS.sector,
    filters.asset !== DEFAULT_FILTERS.asset,
    filters.fragilityMin !== DEFAULT_FILTERS.fragilityMin,
    filters.confidenceMin !== DEFAULT_FILTERS.confidenceMin,
    filters.riskLevel !== DEFAULT_FILTERS.riskLevel,
    filters.sort !== DEFAULT_FILTERS.sort,
    selectedCountryId !== null,
  ].filter(Boolean).length

  const resetAdvancedFilters = useCallback(() => {
    setFilters((prev) => ({
      ...prev,
      sector: DEFAULT_FILTERS.sector,
      asset: DEFAULT_FILTERS.asset,
      fragilityMin: DEFAULT_FILTERS.fragilityMin,
      confidenceMin: DEFAULT_FILTERS.confidenceMin,
      riskLevel: DEFAULT_FILTERS.riskLevel,
      sort: DEFAULT_FILTERS.sort,
    }))
    if (selectedCountryId) {
      clearMarketSelection()
    }
  }, [clearMarketSelection, selectedCountryId])

  const balanceSummary = useMemo(() => {
    if (!balanceSheet) return copy.awaitingSelection
    return `${copy.balanceAssets} ${toMoney(balanceSheet.assets)} · ${copy.liabilities} ${toMoney(balanceSheet.liabilities)} · ${copy.equity} ${toMoney(balanceSheet.equity)}`
  }, [balanceSheet, copy])

  const ledgerRows = useMemo(() => {
    if (!balanceSheet) return []
    return [
      ...mapEntries(balanceSheet.assetsBreakdown).map((item) => ({ section: copy.balanceAssets, ...item, key: breakdownKeyLabel(item.key) })),
      ...mapEntries(balanceSheet.liabilitiesBreakdown).map((item) => ({ section: copy.liabilities, ...item, key: breakdownKeyLabel(item.key) })),
      ...mapEntries(balanceSheet.equityBreakdown).map((item) => ({ section: copy.equity, ...item, key: breakdownKeyLabel(item.key) })),
    ]
  }, [balanceSheet, breakdownKeyLabel, copy])

  const reportGenerating = reportDownloadState === 'generating'

  if (booting) {
    const status = startupStatus
    const progress = Math.max(0, Math.min(100, startupProgress))
    const stepText = status
      ? `${copy.startupStep} ${Math.min(status.completedSteps + (status.ready ? 0 : 1), status.totalSteps)} / ${status.totalSteps}`
      : `${copy.startupStep} 1 / 1`
    return (
      <div className="grid min-h-screen place-items-center px-5 pt-24">
        <div className="w-full max-w-xl rounded-2xl border border-cyan-300/20 bg-slate-950/70 p-6 shadow-[0_18px_45px_rgba(4,20,35,0.55)]">
          <p className="text-[10px] uppercase tracking-[0.2em] text-cyan-300">{copy.backendWarmup}</p>
          <h2 className="mt-2 text-2xl font-semibold text-slate-100">{copy.startingServices}</h2>
          <p className="mt-2 text-sm text-slate-300">{status?.message ?? copy.preparingServices}</p>

          <div className="mt-5 rounded-full border border-cyan-300/20 bg-slate-900/80 p-1">
            <div className="h-2.5 rounded-full bg-slate-800">
              <div
                className="h-full rounded-full bg-gradient-to-r from-cyan-300 via-sky-400 to-emerald-300 transition-all duration-500"
                style={{ width: `${progress}%` }}
              />
            </div>
          </div>

          <div className="mt-3 flex items-center justify-between text-xs text-slate-300">
            <span>{stepText}</span>
            <span>{progress}%</span>
          </div>
          <p className="mt-2 text-xs text-slate-400">{status?.currentStep ?? copy.waitingBackend}</p>
          {error && <p className="mt-3 text-xs text-rose-200">{error}</p>}
        </div>
      </div>
    )
  }

  return (
    <>
      <canvas ref={dustCanvasRef} className="pointer-events-none fixed inset-0 -z-10 opacity-70" aria-hidden="true" />

      <div className="mx-auto w-[min(1500px,calc(100%-1.5rem))] pb-5 pt-24" dir={selectedLanguage === 'ar' ? 'rtl' : 'ltr'}>
        <header className="mb-4 flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="mt-1 rounded-xl border border-cyan-300/30 bg-slate-950/70 p-2">
              <svg viewBox="0 0 64 64" className="h-10 w-10" aria-hidden="true">
                <path d="M32 4L52 11V28C52 43.2 43 53.8 32 60C21 53.8 12 43.2 12 28V11L32 4Z" fill="rgba(10,17,29,0.75)" stroke="url(#shieldGlow)" strokeWidth="2.5" />
                <path d="M19 38L26 31L32 34L41 22L47 26" fill="none" stroke="#8EEFFF" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round" />
                <defs>
                  <linearGradient id="shieldGlow" x1="0" x2="1" y1="0" y2="1">
                    <stop offset="0%" stopColor="#47C1FF" />
                    <stop offset="100%" stopColor="#745DFF" />
                  </linearGradient>
                </defs>
              </svg>
            </div>
            <div>
              <p className="text-[10px] uppercase tracking-[0.2em] text-cyan-300">{copy.monitor}</p>
              <h1 className="mt-1 text-3xl font-semibold tracking-tight sm:text-5xl">Balance Sheet</h1>
              <p className="mt-1 max-w-2xl text-sm text-slate-300">
                {copy.tagline}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Badge variant="outline" className="border-cyan-300/30 bg-black/30 px-3 py-1 text-[11px] uppercase tracking-wider text-slate-300">
              {copy.darkMode}
            </Badge>
            <Select value={selectedLanguage} onValueChange={setSelectedLanguage}>
              <SelectTrigger
                aria-label={copy.changeLanguage}
                className="h-8 w-[156px] rounded-full border-cyan-300/30 bg-black/30 px-3 text-[11px] uppercase tracking-wider text-slate-200"
              >
                <span className="flex min-w-0 items-center gap-2">
                  <Languages className="h-3.5 w-3.5 shrink-0 text-cyan-300" aria-hidden="true" />
                  <SelectValue placeholder={copy.language} />
                </span>
              </SelectTrigger>
              <SelectContent className="border-cyan-300/20 bg-slate-950 text-slate-100">
                {languageOptions.map((language) => (
                  <SelectItem key={language.code} value={language.code}>
                    {language.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <Button className="rounded-full bg-gradient-to-r from-sky-500 to-violet-500 text-white" onClick={() => document.getElementById('master')?.scrollIntoView({ behavior: 'smooth' })}>
              {copy.launch}
            </Button>
          </div>
        </header>

        <div className="sticky top-20 z-30 mb-4 rounded-xl border border-amber-300/25 bg-slate-950/95 px-4 py-3 text-xs leading-5 text-amber-100 shadow-lg backdrop-blur">
          {copy.disclaimerNotice}
        </div>

        <section className="relative z-10 grid gap-4 lg:grid-cols-[1.03fr_1.08fr]">
          <Card className="border-cyan-300/20 bg-slate-950/40 backdrop-blur">
            <CardHeader>
              <p className="text-[10px] uppercase tracking-[0.2em] text-cyan-300">{copy.discover}</p>
              <CardTitle className="text-4xl leading-[0.95] tracking-tight sm:text-6xl">
                {copy.heroTitle}
              </CardTitle>
              <CardDescription className="max-w-2xl text-base leading-7 text-slate-300">
                {copy.heroDescription}
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div ref={heroSearchRef} className="relative z-20 mb-3 isolate">
                <div className="flex items-center gap-2 rounded-full border border-cyan-300/20 bg-slate-950/70 p-2 pl-4">
                  <Input
                    value={searchDraft}
                    onFocus={() => setSearchDropdownOpen('hero')}
                    onKeyDown={handleSearchKeyDown}
                    onChange={(event) => {
                      updateSearchDraft(event.target.value, 'hero')
                    }}
                    placeholder={copy.search}
                    className="border-none bg-transparent shadow-none"
                  />
                  <Button
                    className="rounded-full bg-gradient-to-r from-sky-500 to-violet-500 text-white"
                    onClick={submitSearch}
                  >
                    {isSearchLoading && <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" aria-hidden="true" />}
                    {copy.scan}
                  </Button>
                </div>
                {searchDropdownOpen === 'hero' && searchDraft.trim() && !hasPendingSearchDraft && (
                  <div className="absolute left-0 right-0 top-[calc(100%+0.45rem)] z-30 max-h-72 overflow-auto rounded-xl border border-cyan-300/20 bg-slate-950/95 p-1 shadow-xl">
                    {isSearchLoading && (
                      <div className="px-3 py-2.5">
                        <ListProgressIndicator label={copy.refreshingList} progress={listProgress} compact />
                      </div>
                    )}
                    {!isSearchLoading && companySearchSuggestions.map((company) => (
                      <button
                        key={`hero-search-${company.id}`}
                        className="block w-full rounded-lg px-3 py-2 text-left transition hover:bg-cyan-500/10"
                        onClick={() => selectSearchSuggestion(company)}
                      >
                        <span className="block text-sm text-slate-100">{company.name}</span>
                        <span className="block text-xs text-slate-400">
                          {stockCodeFromCompany(company)} · {companyCountryName(company)}
                        </span>
                      </button>
                    ))}
                    {!isSearchLoading && !companySearchSuggestions.length && (
                      <p className="px-3 py-2 text-xs text-slate-400">{copy.noRelatedCompanies}</p>
                    )}
                  </div>
                )}
              </div>
              <p className="text-xs text-slate-400">{copy.sampleNote}</p>

              <div className="mt-5 grid overflow-hidden rounded-2xl border border-cyan-300/20 bg-black/20 sm:grid-cols-3">
                <div className="p-4">
                  <p className="text-[11px] uppercase tracking-wider text-slate-400">{copy.companiesMonitored}</p>
                  <p className="mt-2 text-4xl font-semibold">{kpis?.companyCount ?? 0}</p>
                  <p className="mt-1 text-xs text-slate-400">{copy.visibleScope}</p>
                </div>
                <div className="border-t border-cyan-300/10 p-4 sm:border-l sm:border-t-0">
                  <p className="text-[11px] uppercase tracking-wider text-slate-400">{copy.highFragilityIn} {kpis?.year ?? year}</p>
                  <p className="mt-2 text-4xl font-semibold">{kpis?.highFragilityCount ?? 0}</p>
                  <p className="mt-1 text-xs text-slate-400">{copy.thresholdAt} {(kpis?.highFragilityThreshold ?? 80)} {copy.andAbove}</p>
                </div>
                <div className="border-t border-cyan-300/10 p-4 sm:border-l sm:border-t-0">
                  <p className="text-[11px] uppercase tracking-wider text-slate-400">{copy.averageSystemicConfidence}</p>
                  <p className="mt-2 text-4xl font-semibold">{kpis?.averageConfidence ?? 0}%</p>
                  <p className="mt-1 text-xs text-slate-400">{copy.modelCertainty}</p>
                </div>
              </div>
            </CardContent>
          </Card>

          <Card className="relative overflow-hidden border-cyan-300/20 bg-slate-950/40 backdrop-blur">
            <CardContent className="relative h-[590px] p-0">
              <div className="absolute left-5 top-5 z-10 flex flex-wrap gap-2">
                <Badge variant="outline" className="border-cyan-300/40 bg-black/30 text-[10px] uppercase tracking-wider text-slate-300">{copy.rotatableEarth}</Badge>
                <Badge variant="outline" className="border-cyan-300/40 bg-black/30 text-[10px] uppercase tracking-wider text-slate-300">{copy.clickableMarkets}</Badge>
                <Badge variant="outline" className="border-cyan-300/40 bg-black/30 text-[10px] uppercase tracking-wider text-slate-300">{copy.neonTheme}</Badge>
              </div>
              <canvas ref={globeCanvasRef} className="h-full w-full bg-gradient-to-b from-sky-900/20 to-slate-950/80" aria-label={copy.globeLabel} />
              <p className="pointer-events-none absolute left-5 top-[74px] z-10 max-w-[280px] rounded-md border border-cyan-300/10 bg-black/20 px-2.5 py-1.5 text-[11px] leading-4 text-slate-300/70 backdrop-blur-sm">
                {copy.globeHint}
              </p>
              {globeTooltip && <div className="absolute right-5 top-5 rounded-full border border-cyan-300/40 bg-black/75 px-3 py-1 text-xs text-cyan-100">{globeTooltip}</div>}
            </CardContent>
            <div className="pointer-events-none absolute inset-x-0 bottom-0 z-20">
              <div className="border-t border-cyan-300/20 bg-slate-950/82 p-3 shadow-[0_-10px_26px_rgba(8,26,46,0.5)] backdrop-blur-md">
                <p className="mb-2 px-1 text-[11px] uppercase tracking-[0.18em] text-cyan-200/90">{copy.markets}</p>
                <div className="flex flex-wrap items-center justify-center gap-2">
                  <button
                    data-country-switch="true"
                    className={cn(
                      'pointer-events-auto rounded-full border px-3 py-1.5 text-xs transition-colors',
                      selectedCountryId === null
                        ? 'border-cyan-300/70 bg-cyan-500/20 text-cyan-100'
                        : 'border-cyan-300/20 bg-black/35 text-slate-300 hover:border-cyan-300/45 hover:text-cyan-100',
                    )}
                    onClick={clearMarketSelection}
                  >
                    {copy.allMarkets}
                  </button>
                  {markets.map((market) => (
                    <button
                      key={market.id}
                      data-country-switch="true"
                      className={cn(
                        'pointer-events-auto rounded-full border px-3 py-1.5 text-xs transition-colors',
                        selectedCountryId === market.id
                          ? 'border-cyan-300/70 bg-cyan-500/20 text-cyan-100'
                          : 'border-cyan-300/20 bg-black/35 text-slate-300 hover:border-cyan-300/45 hover:text-cyan-100',
                      )}
                      onClick={() => focusMarket(market)}
                    >
                      {marketName(market.id, market.name)}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </Card>
        </section>

        <Card className="relative z-10 mt-5 border-cyan-300/15 bg-slate-950/45 p-4">
          <div className="grid gap-3 lg:grid-cols-[1.2fr_3fr]">
            <div ref={filterSearchRef} className="relative z-20 isolate">
              <div className="flex items-center gap-2">
                <Input
                  value={searchDraft}
                  onFocus={() => setSearchDropdownOpen('filter')}
                  onKeyDown={handleSearchKeyDown}
                  onChange={(event) => {
                    updateSearchDraft(event.target.value, 'filter')
                  }}
                  placeholder={copy.search}
                  className="h-10 border-cyan-300/20 bg-slate-950/50"
                />
                <Button
                  className="h-10 shrink-0 rounded-full bg-gradient-to-r from-sky-500 to-violet-500 px-4 text-white"
                  onClick={submitSearch}
                >
                  {isSearchLoading && <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" aria-hidden="true" />}
                  {copy.scan}
                </Button>
              </div>
              {searchDropdownOpen === 'filter' && searchDraft.trim() && !hasPendingSearchDraft && (
                <div className="absolute left-0 right-0 top-[calc(100%+0.35rem)] z-30 max-h-72 overflow-auto rounded-xl border border-cyan-300/20 bg-slate-950/95 p-1 shadow-xl">
                  {isSearchLoading && (
                    <div className="px-3 py-2.5">
                      <ListProgressIndicator label={copy.refreshingList} progress={listProgress} compact />
                    </div>
                  )}
                  {!isSearchLoading && companySearchSuggestions.map((company) => (
                    <button
                      key={`filter-search-${company.id}`}
                      className="block w-full rounded-lg px-3 py-2 text-left transition hover:bg-cyan-500/10"
                      onClick={() => selectSearchSuggestion(company)}
                    >
                      <span className="block text-sm text-slate-100">{company.name}</span>
                      <span className="block text-xs text-slate-400">
                        {stockCodeFromCompany(company)} · {companyCountryName(company)}
                      </span>
                    </button>
                  ))}
                  {!isSearchLoading && !companySearchSuggestions.length && (
                    <p className="px-3 py-2 text-xs text-slate-400">{copy.noRelatedCompanies}</p>
                  )}
                </div>
              )}
            </div>
            <div className={cn(
              'grid grid-cols-1 gap-2 sm:grid-cols-2',
              hasIndustryFilters ? 'xl:grid-cols-4' : 'xl:grid-cols-3',
            )}>
              <Select
                value={String(year)}
                onValueChange={(value) => {
                  const nextYear = Number(value)
                  setYear(nextYear)
                  setDetailYear(nextYear)
                }}
              >
                <SelectTrigger className="h-10 border-cyan-300/20 bg-slate-950/50">
                  <SelectValue placeholder={copy.year} />
                </SelectTrigger>
                <SelectContent>
                  {years.map((itemYear) => (
                    <SelectItem key={itemYear} value={String(itemYear)}>
                      {itemYear}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>

              {hasIndustryFilters && (
                <Select value={filters.sector} onValueChange={(value) => setFilters((prev) => ({ ...prev, sector: value }))}>
                  <SelectTrigger className="h-10 border-cyan-300/20 bg-slate-950/50">
                    <SelectValue placeholder="Industry" />
                  </SelectTrigger>
                  <SelectContent>
                    {sectors.map((sector) => (
                      <SelectItem key={sector} value={sector}>
                        {sector === ALL_INDUSTRIES ? 'All industries' : sector}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              )}

              <Select value={filters.asset} onValueChange={(value) => setFilters((prev) => ({ ...prev, asset: value }))}>
                <SelectTrigger className="h-10 border-cyan-300/20 bg-slate-950/50">
                  <SelectValue placeholder={copy.assetSize} />
                </SelectTrigger>
                <SelectContent>
                  {assetBuckets.map((asset) => (
                    <SelectItem key={asset} value={asset}>
                      {assetBucketLabel(asset)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>

              <Select value={filters.riskLevel} onValueChange={(value) => setFilters((prev) => ({ ...prev, riskLevel: value }))}>
                <SelectTrigger className="h-10 border-cyan-300/20 bg-slate-950/50">
                  <SelectValue placeholder="Risk level" />
                </SelectTrigger>
                <SelectContent>
                  {riskLevels.map((riskLevel) => (
                    <SelectItem key={riskLevel} value={riskLevel}>
                      {riskLevel === ALL_RISK_LEVELS ? 'All risk levels' : riskLevel}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>

              <Select value={filters.sort} onValueChange={(value) => setFilters((prev) => ({ ...prev, sort: value as CompanySort }))}>
                <SelectTrigger className="h-10 border-cyan-300/20 bg-slate-950/50">
                  <SelectValue placeholder="Sort" />
                </SelectTrigger>
                <SelectContent>
                  {SORT_OPTIONS.map((option) => (
                    <SelectItem key={option.value} value={option.value}>
                      {option.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>

              <div className={cn(
                'rounded-md border border-cyan-300/20 bg-slate-950/50 px-3 py-2',
                !hasIndustryFilters && 'xl:col-span-1',
              )}>
                <p className="mb-2 text-xs text-slate-300">{copy.fragility} &ge; {filters.fragilityMin}</p>
                <Slider
                  min={0}
                  max={100}
                  value={[filters.fragilityMin]}
                  onValueChange={(value) => setFilters((prev) => ({ ...prev, fragilityMin: value[0] ?? 0 }))}
                />
              </div>

              <div className={cn(
                'rounded-md border border-cyan-300/20 bg-slate-950/50 px-3 py-2',
                !hasIndustryFilters && 'xl:col-span-1',
              )}>
                <p className="mb-2 text-xs text-slate-300">{copy.confidence} &ge; {filters.confidenceMin}%</p>
                <Slider
                  min={0}
                  max={100}
                  value={[filters.confidenceMin]}
                  onValueChange={(value) => setFilters((prev) => ({ ...prev, confidenceMin: value[0] ?? 0 }))}
                />
              </div>

              <div className={cn(
                'flex min-h-10 items-center justify-between gap-2 rounded-md border border-cyan-300/20 bg-slate-950/50 px-3 py-2',
                !hasIndustryFilters && 'sm:col-span-2 xl:col-span-1',
              )}>
                <span className="text-xs text-slate-300">{activeFilterCount} active filters</span>
                <Button
                  variant="outline"
                  className="h-7 border-cyan-300/30 bg-black/20 px-2 text-xs text-slate-200 hover:bg-black/40"
                  onClick={resetAdvancedFilters}
                >
                  Reset
                </Button>
              </div>
            </div>
          </div>
        </Card>

        <section id="master" className="mt-5">
          <Card className="border-cyan-300/15 bg-slate-950/45">
            <CardHeader className="flex-row items-start justify-between gap-3 space-y-0">
              <div>
                <p className="text-[10px] uppercase tracking-[0.2em] text-cyan-300">{copy.dashboard}</p>
                <CardTitle className="mt-2 text-2xl">{copy.stream}</CardTitle>
                <CardDescription>{copy.streamDescription}</CardDescription>
              </div>
              <Badge variant="outline" className="border-cyan-300/40 bg-black/30 px-3 py-1.5 text-slate-200">
                {selectedCountry ? marketName(selectedCountry.id, selectedCountry.name) : copy.allMarketsLower}
              </Badge>
            </CardHeader>

            <CardContent>
              <div className="mb-2 grid grid-cols-[2.2fr_1fr_.9fr_.9fr_1fr] gap-2 px-2 text-[10px] uppercase tracking-wider text-slate-400">
                <span>{copy.company}</span>
                <span>{copy.assets}</span>
                <span>{copy.fragility}</span>
                <span>{copy.confidence}</span>
                <span>{copy.trend}</span>
              </div>
              <div className="space-y-2">
                {loadingList && (
                  <div className="grid min-h-[280px] place-items-center rounded-xl border border-cyan-300/15 bg-black/25">
                    <ListProgressIndicator label={copy.refreshingList} progress={listProgress} />
                  </div>
                )}
                {!loadingList && !companies.length && (
                  <div className="grid min-h-[220px] place-items-center rounded-xl border border-cyan-300/15 bg-black/20 px-4 text-center">
                    <p className="text-sm text-slate-400">{copy.noCompaniesMatch}</p>
                  </div>
                )}
                {!loadingList && companies.map((company) => (
                  <button
                    key={company.id}
                    className={cn(
                      'grid w-full grid-cols-[2.2fr_1fr_.9fr_.9fr_1fr] items-center gap-2 rounded-xl border border-cyan-300/10 bg-black/30 p-3 text-left transition hover:border-cyan-300/30 hover:bg-black/45',
                      selectedCompanyId === company.id && 'border-cyan-300/50 bg-sky-900/20',
                    )}
                    onClick={() => {
                      clearReportDownloadNotice()
                      setSelectedCompanyId(company.id)
                      scrollToDetailSection()
                    }}
                  >
                    <span>
                      <strong className="block text-sm">{company.name}</strong>
                      <small className="text-xs text-slate-400">
                        {stockCodeFromCompany(company)} · {companyCountryName(company)}
                      </small>
                    </span>
                    <span className="text-sm text-slate-200">{toMoney(company.snapshot.assets)}</span>
                    <span>
                      <Badge className={cn('border', riskClass(company.riskLevel, company.riskState))}>{company.snapshot.fragility}</Badge>
                    </span>
                    <span className="block w-full max-w-[120px]">
                      <span className="block text-sm text-slate-100">{company.snapshot.confidence}%</span>
                      <span className="mt-1.5 block h-1 w-full overflow-hidden rounded-full border border-cyan-200/15 bg-slate-900/65">
                        <span
                          className={cn('block h-full rounded-full', confidenceBarClass(company.snapshot.confidence))}
                          style={{ width: `${Math.max(4, Math.min(100, company.snapshot.confidence))}%` }}
                        />
                      </span>
                    </span>
                    <span>
                      <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="h-7 w-full min-w-[100px] overflow-hidden rounded-sm" style={{ overflow: 'hidden' }}>
                        <defs>
                          <clipPath id={`spark-clip-${company.id}`}>
                            <rect x="2" y="2" width="96" height="96" rx="3" ry="3" />
                          </clipPath>
                        </defs>
                        <polyline
                          fill="none"
                          stroke="#79efff"
                          strokeWidth="3"
                          strokeLinecap="round"
                          clipPath={`url(#spark-clip-${company.id})`}
                          points={toSparklinePoints(company.sparklineFragility)}
                        />
                      </svg>
                    </span>
                  </button>
                ))}
              </div>
              {!loadingList && (
              <div className="mt-3 flex items-center justify-between px-2">
                <p className="text-xs text-slate-400">{copy.showing} {companies.length} {copy.companies}</p>
                {canExpandCompanies && (
                  <Button
                    variant="outline"
                    className="h-8 border-cyan-300/30 bg-black/30 px-3 text-xs text-slate-200 hover:bg-black/50"
                    onClick={() => setCompanyDisplayLimit((prev) => Math.min(prev + COMPANY_DISPLAY_STEP, MAX_COMPANY_DISPLAY_LIMIT))}
                  >
                    {copy.expand} (+{COMPANY_DISPLAY_STEP})
                  </Button>
                )}
              </div>
              )}
            </CardContent>
          </Card>
        </section>

        <section ref={detailSectionRef} className="mt-5 space-y-4">
          <Card className="border-cyan-300/15 bg-slate-950/45">
            <CardHeader className="flex-row items-start justify-between gap-3 space-y-0">
              <div>
                <p className="text-[10px] uppercase tracking-[0.2em] text-cyan-300">{copy.detail}</p>
                <CardTitle className="mt-2 text-2xl">{detail?.name ?? copy.selectCompany}</CardTitle>
                <CardDescription>
                  {detail
                    ? marketName(detail.countryId, detail.country)
                    : copy.clickRowHint}
                </CardDescription>
              </div>
              <div className="flex max-w-full flex-col items-end gap-2">
                <div className="flex flex-wrap items-center justify-end gap-2">
                  <Button
                    variant="outline"
                    className={cn(
                      'h-9 rounded-full border px-3 text-xs',
                      reportGenerating
                        ? 'cursor-wait border-slate-500/30 bg-slate-800/70 text-slate-300 hover:bg-slate-800/70'
                        : 'border-cyan-300/35 bg-cyan-500/12 text-cyan-100 hover:bg-cyan-500/20',
                    )}
                    disabled={!selectedCompanyId || reportGenerating}
                    onClick={() => {
                      void handleDownloadLatestReport()
                    }}
                  >
                    {reportGenerating ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                    ) : (
                      <Download className="h-3.5 w-3.5" aria-hidden="true" />
                    )}
                    {reportGenerating ? copy.reportGenerating : copy.reportButton}
                  </Button>
                  <Badge variant="outline" className="border-cyan-300/40 bg-black/30 px-3 py-1.5 text-slate-200">
                    {copy.viewingYear} {detailYear}
                  </Badge>
                </div>
                {(reportGenerating || reportDownloadMessage) && (
                  <p
                    className={cn(
                      'max-w-sm text-right text-xs leading-5',
                      reportDownloadState === 'error' ? 'text-rose-200' : 'text-slate-300',
                    )}
                  >
                    {reportDownloadMessage || copy.reportPreparing}
                  </p>
                )}
                <p className="max-w-sm text-right text-[11px] leading-4 text-slate-400">
                  {copy.reportDisclaimer}
                </p>
              </div>
            </CardHeader>

            <CardContent className="grid gap-3 lg:grid-cols-[0.72fr_1.28fr]">
              <div className="rounded-2xl border border-cyan-300/20 bg-black/25 p-5">
                <FragilityPulseScore
                  score={detail?.fragilityScore}
                  confidenceScore={detail?.confidenceScore}
                  confidenceLevel={knownLabel(detail?.confidenceLevel)}
                  leverage={detail?.snapshot.leverage}
                  currentRatio={detail?.snapshot.currentRatio}
                  showLiveIndicator
                  labels={{
                    confidenceLevel: copy.confidenceLevel,
                    leverage: copy.leverage,
                    currentRatio: copy.currentRatio,
                  }}
                />
                {(detail?.confidenceScore ?? 100) < 70 && (
                  <p className="mt-3 rounded-lg border border-amber-300/30 bg-amber-500/15 p-2 text-xs text-amber-100">
                    {copy.dataCoverageLimited}
                  </p>
                )}
                <ConfidenceDial
                  confidenceScore={detail?.confidenceScore}
                  confidenceLevel={knownLabel(detail?.confidenceLevel)}
                  compact
                />

                <div className="mt-4 rounded-xl border border-cyan-300/15 bg-black/20 p-4">
                  <p className="text-sm font-semibold text-slate-100">{copy.aiInsight}</p>
                  <p className="mt-2 text-sm leading-6 text-slate-200">
                    {loadingDetail
                      ? copy.loadingCompany
                      : (insight?.aiExplanation ??
                        copy.reasoningPlaceholder)}
                  </p>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {(insight?.topRiskDrivers ?? []).map((tag) => (
                      <Badge key={`${tag.label}-${tag.value}`} variant="outline" className="border-cyan-300/25 bg-black/40 text-slate-200">
                        {tag.label}: {tag.value}
                      </Badge>
                    ))}
                  </div>
                </div>
              </div>

              <div className="space-y-3">
                <FinancialScoringRadar
                  detail={detail}
                  loading={loadingDetail}
                  language={selectedLanguage}
                  scoringTrends={scoringTrends}
                  peerConstellation={peerConstellation}
                />
              </div>
            </CardContent>
          </Card>

          <Card className="border-cyan-300/15 bg-slate-950/45">
            <CardHeader className="flex-row items-start justify-between gap-3 space-y-0">
              <div>
                <p className="text-[10px] uppercase tracking-[0.2em] text-cyan-300">{copy.timeSeries}</p>
                <CardTitle className="mt-2 text-xl">{copy.trajectoryTitle}</CardTitle>
              </div>
              <div className="flex gap-3 text-xs text-slate-300">
                <span className="flex items-center gap-1"><span className="h-2 w-5 rounded-full bg-cyan-300" />{copy.fragility}</span>
                <span className="flex items-center gap-1"><span className="h-2 w-5 rounded-full bg-amber-300" />{copy.totalDebt}</span>
              </div>
            </CardHeader>
            <CardContent>
              <div className="relative overflow-hidden rounded-xl border border-cyan-300/15 bg-black/25">
                <svg viewBox="0 0 900 320" preserveAspectRatio="xMidYMid meet" className="block h-auto w-full" aria-label={copy.historyChart}>
                  {fragilityTicks.map((tick) => {
                    const top = 24
                    const bottom = 34
                    const left = 64
                    const right = 64
                    const height = 320 - top - bottom
                    const y = top + (1 - tick / 100) * height
                    return (
                      <g key={`frag-grid-${tick}`}>
                        <line x1={left} x2={900 - right} y1={y} y2={y} stroke="rgba(148,163,184,0.22)" strokeDasharray="4 4" />
                        <text x={left - 12} y={y + 4} textAnchor="end" className="fill-cyan-200/90 text-[10px]">{tick}</text>
                      </g>
                    )
                  })}

                  {debtTicks.map((tick, index) => {
                    const top = 24
                    const bottom = 34
                    const right = 64
                    const height = 320 - top - bottom
                    const ratio = (tick - debtRange.min) / Math.max(0.001, debtRange.max - debtRange.min)
                    const y = top + (1 - Math.max(0, Math.min(1, ratio))) * height
                    return (
                      <text key={`debt-axis-${index}`} x={900 - right + 12} y={y + 4} textAnchor="start" className="fill-amber-200/90 text-[10px]">
                        {toMoney(tick)}
                      </text>
                    )
                  })}

                  <polyline points={debtLinePoints} fill="none" stroke="rgba(251,191,36,0.95)" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" />
                  <polyline points={historyPoints} fill="none" stroke="#5cecff" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" />

                  {activeHistoryPoint && (
                    <>
                      <line x1={activeHistoryX} x2={activeHistoryX} y1={24} y2={286} stroke="rgba(120, 241, 255, 0.35)" strokeDasharray="4 4" />
                      <circle cx={activeHistoryX} cy={activeFragilityY} r={6} fill="#5cecff" stroke="rgba(255,255,255,0.8)" strokeWidth={2} />
                      <circle cx={activeHistoryX} cy={activeDebtY} r={6} fill="rgba(251,191,36,1)" stroke="rgba(255,251,235,0.9)" strokeWidth={2} />
                    </>
                  )}
                  <rect
                    x={0}
                    y={0}
                    width={900}
                    height={320}
                    fill="transparent"
                    onMouseMove={(event) => {
                      if (!history.length) return
                      const bounds = event.currentTarget.getBoundingClientRect()
                      const svgX = ((event.clientX - bounds.left) / bounds.width) * 900
                      let nearestIndex = 0
                      let nearestDistance = Number.POSITIVE_INFINITY
                      history.forEach((_, index) => {
                        const x = history.length === 1 ? 40 : 40 + (index / (history.length - 1)) * 820
                        const distance = Math.abs(svgX - x)
                        if (distance < nearestDistance) {
                          nearestDistance = distance
                          nearestIndex = index
                        }
                      })
                      setHoveredHistoryIndex(nearestIndex)
                    }}
                    onMouseLeave={() => setHoveredHistoryIndex(null)}
                  />
                </svg>
                {activeHistoryPoint && (
                  <div
                    className="pointer-events-none absolute rounded-md border border-cyan-300/40 bg-slate-950/90 px-3 py-2 text-xs leading-5 text-cyan-100 shadow-lg"
                    style={{
                      left: `${Math.min(Math.max((activeHistoryX / 900) * 100 + 1.5, 2), 73)}%`,
                      top: `${Math.min(Math.max((Math.min(activeFragilityY, activeDebtY) / 320) * 100 - 10, 2), 76)}%`,
                    }}
                  >
                    <p className="font-medium text-cyan-100">{copy.year} {activeHistoryPoint.year}</p>
                    <p className="text-cyan-100">{copy.fragility}: {activeHistoryPoint.fragility}</p>
                    <p className="text-amber-100">{copy.debt}: {toMoney(activeHistoryPoint.totalDebt)}</p>
                  </div>
                )}
              </div>

              <div className="mt-4">
                <div className="mb-2 flex items-center justify-between text-xs text-slate-300">
                  <span>{copy.historicalPlayback}</span>
                  <span>{detailYear}</span>
                </div>
                <Slider
                  min={Math.min(...years, 2017)}
                  max={Math.max(...years, 2026)}
                  step={1}
                  value={[detailYear]}
                  onValueChange={(value) => setDetailYear(value[0] ?? detailYear)}
                />
                <div className="mt-2 flex justify-between text-[10px] text-slate-400">
                  {years.map((tick) => (
                    <span key={tick}>{tick}</span>
                  ))}
                </div>
                {selectedYearHistory && (
                  <p className="mt-2 text-xs text-slate-300">
                    {copy.year} {selectedYearHistory.year}: {copy.fragility} {selectedYearHistory.fragility}, {copy.debt} {toMoney(selectedYearHistory.totalDebt)}
                  </p>
                )}
              </div>
            </CardContent>
          </Card>

          <Card className="border-cyan-300/15 bg-slate-950/45">
            <CardHeader className="flex-row items-start justify-between gap-3 space-y-0">
              <div>
                <p className="text-[10px] uppercase tracking-[0.2em] text-cyan-300">{copy.balanceBreakdown}</p>
                <CardTitle className="mt-2 text-xl">{copy.fundingTitle}</CardTitle>
              </div>
              <Badge variant="outline" className="border-cyan-300/40 bg-black/30 px-3 py-1.5 text-slate-200">
                {balanceSummary}
              </Badge>
            </CardHeader>
            <CardContent className="grid gap-3 xl:grid-cols-[1.1fr_0.9fr]">
              {loadingBalanceSheet ? (
                <div className="grid min-h-[180px] place-items-center rounded-xl border border-cyan-300/15 bg-black/25">
                  <ListProgressIndicator label={copy.loadingCompany} progress={72} compact />
                </div>
              ) : balanceSheet ? (
                <div className="grid gap-3 md:grid-cols-3">
                  <Breakdown title={copy.balanceAssets} items={localizedBreakdownEntries(balanceSheet.assetsBreakdown)} color="#45b6ff" />
                  <Breakdown title={copy.liabilities} items={localizedBreakdownEntries(balanceSheet.liabilitiesBreakdown)} color="#ff5a7f" />
                  <Breakdown title={copy.equity} items={localizedBreakdownEntries(balanceSheet.equityBreakdown)} color="#32e397" />
                </div>
              ) : (
                <p className="text-sm text-slate-400">{copy.awaitingSelection}</p>
              )}

              <div className="rounded-xl border border-cyan-300/15 bg-black/25 p-3">
                <p className="mb-3 text-sm font-semibold text-slate-100">{copy.ledgerView}</p>
                <div className="max-h-[280px] space-y-1 overflow-auto pr-1">
                  {loadingBalanceSheet && (
                    <p className="rounded-md border border-cyan-300/10 bg-black/20 px-2 py-2 text-xs text-slate-400">
                      {copy.loadingCompany}
                    </p>
                  )}
                  {!loadingBalanceSheet && ledgerRows.map((row) => (
                    <div key={`${row.section}-${row.key}`} className="grid grid-cols-[0.7fr_1.2fr_0.8fr] gap-2 rounded-md border border-cyan-300/10 bg-black/20 px-2 py-1.5 text-xs">
                      <span className="text-slate-400">{row.section}</span>
                      <span className="text-slate-200 capitalize">{row.key}</span>
                      <span className="text-right text-slate-200">{toMoney(row.value)}</span>
                    </div>
                  ))}
                  {!loadingBalanceSheet && !ledgerRows.length && (
                    <p className="rounded-md border border-cyan-300/10 bg-black/20 px-2 py-2 text-xs text-slate-400">
                      {copy.awaitingSelection}
                    </p>
                  )}
                </div>
              </div>
            </CardContent>
          </Card>
        </section>

        <p className="mt-4 text-xs text-slate-400">
          {copy.developmentNote}
        </p>
        {error && <p className="mt-2 text-sm text-rose-200">{error}</p>}
      </div>

      <aside
        ref={drawerRef}
        dir={selectedLanguage === 'ar' ? 'rtl' : 'ltr'}
        className={cn(
          'fixed right-0 top-20 z-40 h-[calc(100%-5rem)] w-full max-w-md overflow-auto border-l border-cyan-300/15 bg-slate-950/95 p-5 transition-transform duration-300 ease-out',
          drawerOpen ? 'translate-x-0' : 'translate-x-full',
        )}
      >
        <div className="pr-8">
          <button
            className="absolute right-4 top-4 rounded-full border border-cyan-300/30 px-2.5 py-1 text-xs text-slate-200"
            onClick={() => setDrawerOpen(false)}
          >
            x
          </button>
          <div className="pr-8">
            <p className="text-[10px] uppercase tracking-[0.2em] text-cyan-300">{copy.countryScope}</p>
            <h3 className="mt-2 text-2xl font-semibold">{selectedCountry ? marketName(selectedCountry.id, selectedCountry.name) : copy.chooseMarket}</h3>
            <p className="mt-1 text-sm text-slate-300">
              {copy.drawerHint}
            </p>
          </div>

          <div className="mt-4 space-y-3">
            <Input
              value={drawerSearch}
              onChange={(event) => setDrawerSearch(event.target.value)}
              onKeyDown={handleDrawerSearchKeyDown}
              placeholder={copy.searchMarketCompanies}
              className="border-cyan-300/20 bg-slate-950/70"
            />
            <Button
              className="h-10 rounded-full bg-gradient-to-r from-sky-500 to-violet-500 text-white"
              onClick={submitDrawerSearch}
            >
              {loadingMarketCompanies && <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" aria-hidden="true" />}
              {copy.scan}
            </Button>

            <div className="grid grid-cols-1 gap-2">
              <Select value={drawerAsset} onValueChange={setDrawerAsset}>
                <SelectTrigger className="border-cyan-300/20 bg-slate-950/70">
                  <SelectValue placeholder={copy.assetSize} />
                </SelectTrigger>
                <SelectContent>
                  {assetBuckets.map((asset) => (
                    <SelectItem key={asset} value={asset}>
                      {assetBucketLabel(asset)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-2">
              {loadingMarketCompanies && (
                <p className="rounded-lg border border-cyan-300/15 bg-black/20 p-3 text-sm text-slate-300">
                  {copy.loadingCompaniesFor} {selectedCountry ? marketName(selectedCountry.id, selectedCountry.name) : copy.selectedMarket}...
                </p>
              )}
              {marketCompanies.map((company) => (
                <button
                  key={company.id}
                  className="w-full rounded-2xl border border-cyan-300/20 bg-black/35 p-4 text-left transition hover:border-cyan-300/45 hover:bg-black/50"
                  onClick={() => {
                    clearReportDownloadNotice()
                    setSelectedCompanyId(company.id)
                    setDrawerOpen(false)
                    scrollToDetailSection()
                  }}
                >
                  <strong className="block text-base font-semibold text-slate-100">{company.name}</strong>
                  <span className="mt-1 block text-xs text-slate-400">{stockCodeFromCompany(company)}</span>
                  <div className="mt-3 flex items-center justify-between gap-2">
                    <Badge className={cn('border text-sm', riskClass(company.riskLevel, company.riskState))}>
                      {copy.fragility} {company.snapshot.fragility}
                    </Badge>
                    <span className="text-sm text-slate-200">{copy.confidence} {company.snapshot.confidence}%</span>
                  </div>
                </button>
              ))}
              {!loadingMarketCompanies && !marketCompanies.length && (
                <p className="rounded-lg border border-cyan-300/15 bg-black/20 p-3 text-sm text-slate-400">
                  {copy.noCompaniesInMarket}
                </p>
              )}
            </div>
          </div>
        </div>
      </aside>
    </>
  )
}

export default App
