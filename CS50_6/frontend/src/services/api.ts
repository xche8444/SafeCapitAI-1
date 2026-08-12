import axios from 'axios';

const api = axios.create({
  // Reverse-proxied by the main site nginx: /chart-api/* -> CS50_6 Flask backend.
  baseURL: '/chart-api',
  timeout: 60000,  
  headers: { 'Content-Type': 'application/json' },
});

api.interceptors.request.use((config) => {
  const accessToken = localStorage.getItem('safeguardAccessToken');
  const demoEmail = localStorage.getItem('safeguardDemoUserEmail') || 'demo@safeguard.local';
  config.headers = config.headers ?? {};
  if (accessToken) {
    config.headers.Authorization = `Bearer ${accessToken}`;
    delete config.headers['X-Demo-User-Email'];
  } else {
    config.headers['X-Demo-User-Email'] = demoEmail;
  }
  return config;
});

export interface ProductSignalComponent {
  name: string;
  source_horizon: string;
  weight: number;
  status: 'available' | 'unavailable';
  as_of: string | null;
  direction: string;
  score: number;
  evidence: number;
  confidence: number;
  pattern_count: number;
  eligible_pattern_count: number;
  actionable: boolean;
}

export interface ProductPatternSignal {
  contract_version: string;
  engine: 'rulebase' | 'lightgbm';
  engine_version: string;
  status: 'complete' | 'partial';
  ticker: string;
  as_of: string | null;
  final: string;
  score: number;
  raw_score: number;
  raw_signal_strength: number;
  score_scale: string;
  score_meaning: string;
  is_probability: false;
  is_cross_sectional_percentile: false;
  all_components_valid: boolean;
  components: Record<'4h' | '1d' | '5d' | '10d', ProductSignalComponent>;
  details: string[];
  interpretation: string;
  limitations: string[];
}

export interface DetectionResult {
  patterns: Array<{
    pattern: string;
    signal: string;
    family: string;
    name?: string;
    direction?: string;
    score?: number;
    confidence?: number;
    source_horizon?: string;
    input_components?: string[];
    time_interval?: string;
    time?: string;
    end_time?: string | null;
    eligible_for_aggregation?: boolean;
  }>;
  final: string;
  score: number;
  signal?: ProductPatternSignal;
  details: string[];
  interpretation: string;
  cached?: boolean;
  last_updated?: string | null;
  trendIndicator?: {
    state: 'Bullish' | 'Bearish' | 'Sideways' | 'Reversal Risk' | 'High Volatility' | string;
    confidence?: string | null;
    reason?: string | null;
    score?: number | null;
    strength?: number | null;
    volatilityPct?: number | null;
  } | null;
  microTerm?: {
    trend: string;
    value: number;
    confidence?: number | string | null;
    patterns: string[];
  } | null;
  shortTerm?: {
    trend: string;
    value: number;
    confidence?: number | string | null;
    patterns: string[];
  } | null;
  fourHourTerm?: {
  trend: string;
  value: number;
  confidence?: number | string | null;
  patterns: string[];
  } | null;
  midTerm?: {
    trend: string;
    value: number;
    confidence?: number | string | null;
    patterns: string[];
  } | null;
  longTerm?: {
    trend: string;
    value: number;
    confidence?: number | string | null;
    patterns: string[];
  } | null;
  billing?: {
    source: 'cache' | 'live';
    credit_used: number;
    used_free_allowance: boolean;
    force_live?: boolean;
  };
}

export interface PatternsSummary {
  total: number;
  bullish: number;
  bearish: number;
  neutral: number;
}

export interface SavedPattern {
  id: number;
  name: string;
  time: string;
  end_time: string | null;
  signal: string;
  score: number | null;
  time_interval: string;
}

export type TimeInterval = '1h' | '1d' | '1wk' | '1mo' | '3mo';

export interface KlineDataPoint {
  date: string;
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface WatchlistItem {
  symbol: string;
  name: string;
  price: number | null;
  change: number | null;
}

export interface WatchlistQuote {
  symbol: string;
  price: number | null;
  change: number | null;
}

export const fetchKlineData = async (
  symbol: string,
  interval: TimeInterval = '1d',
): Promise<KlineDataPoint[]> => {
  const response = await api.get('/kline', { params: { symbol, interval } });
  return response.data;
};

const POLL_INTERVAL_MS = 1_000;
const MAX_POLLS = 120;

export const runDetection = async (
  symbol: string,
  lang = 'en',
  options?: { forceLive?: boolean; interval?: '30m' | '1h' | '1d' | '1wk' },
): Promise<DetectionResult> => {
  const requestKey = `technical:${symbol}:${Date.now()}:${Math.random().toString(36).slice(2)}`;
  const { data: job } = await api.post('/run-detection', {
    symbol,
    lang,
    interval: options?.interval ?? '1h',
    request_key: requestKey,
    force_live: Boolean(options?.forceLive),
  });
  const billing = {
    source: (job.source ?? 'live') as 'cache' | 'live',
    credit_used: Number(job.credit_used ?? 0),
    used_free_allowance: Boolean(job.used_free_allowance),
    force_live: Boolean(job.force_live),
  };
  if (job.status === 'done' && job.result) {
    return { ...(job.result as DetectionResult), billing };
  }
  const jobId: string = job.job_id;

  for (let i = 0; i < MAX_POLLS; i++) {
    await new Promise((r) => setTimeout(r, POLL_INTERVAL_MS));
    const { data: status } = await api.get(`/run-detection/status/${jobId}`, { params: { lang } });
    if (status.status === 'done') return { ...(status.result as DetectionResult), billing };
    if (status.status === 'failed') throw new Error(status.error ?? 'Detection failed');
  }
  throw new Error('Detection timed out');
};

export const getCachedDetection = async (symbol: string, lang = 'en'): Promise<DetectionResult | null> => {
  try {
    const { data } = await api.get('/detection/cached', { params: { symbol, lang } });
    return data as DetectionResult;
  } catch (err: any) {
    if (err?.response?.status === 404) return null;
    throw err;
  }
};

export interface BillingStatus {
  user: {
    id: number;
    email: string;
  };
  plan: string | null;
  subscription_status: string;
  is_pro: boolean;
  credits: number;
  month: string;
  demo_mode: boolean;
  free_usage: {
    technical: {
      limit: number;
      used: number;
      remaining: number;
    };
    balance_sheet: {
      limit: number;
      used: number;
      remaining: number;
    };
  };
}

export const fetchBillingStatus = async (): Promise<BillingStatus> => {
  const response = await api.get('/billing/status');
  return response.data as BillingStatus;
};

export const addDemoCredits = async (amount = 10): Promise<BillingStatus> => {
  const response = await api.post('/billing/demo/add-credits', { amount });
  return response.data.billing as BillingStatus;
};

export const setDemoPlan = async (plan: 'free' | 'pro'): Promise<BillingStatus> => {
  const response = await api.post('/billing/demo/set-plan', { plan });
  return response.data.billing as BillingStatus;
};

export const fetchNews = async (symbol: string, lang = 'en') => {
  const response = await api.get('/news', { params: { symbol, lang } });
  return response.data;
};

export const fetchReddit = async (symbol: string, lang = 'en') => {
  const response = await api.get('/x_posts', { params: { symbol, lang } });
  return response.data;
};

export const refreshNewsLive = async (symbol: string) => {
  const response = await api.post('/refresh/news', null, { params: { symbol } });
  return response.data as { ok: boolean; symbol: string; fetched?: number; inserted?: number; error?: string };
};

export const refreshSocialLive = async (symbol: string, daysBack = 3) => {
  const response = await api.post('/refresh/social', null, { params: { symbol, days_back: daysBack } });
  return response.data as {
    ok: boolean;
    symbol: string;
    reddit_inserted?: number;
    stocktwits_inserted?: number;
    reddit_error?: string;
    stocktwits_error?: string;
  };
};

// ── Agent / portfolio endpoints (Sprint 4) ──────────────────────────────────

export interface AgentSourceBreakdown {
  score: number;            // signed [-1, 1]
  score_pct: number;        // display [0, 100]
  confidence: number;
  key_drivers: string[];
  reasoning: string;
  sample_count: number;
  scored_at: string | null;
}

export interface AgentScoreResponse {
  ticker: string;
  news: AgentSourceBreakdown | null;
  social: AgentSourceBreakdown | null;
  fundamentals: AgentSourceBreakdown | null;
}

export const fetchAgentScore = async (symbol: string): Promise<AgentScoreResponse> => {
  const response = await api.get('/agent/score', { params: { symbol } });
  return response.data;
};

export interface PortfolioHolding {
  ticker: string;
  weight_pct: number;
  combined_score: number;
  news: AgentSourceBreakdown | null;
  social: AgentSourceBreakdown | null;
  fundamentals: AgentSourceBreakdown | null;
}

export interface PortfolioSnapshot {
  ok: boolean;
  error?: string;
  generated_at?: string;
  max_positions?: number;
  cash_pct?: number;
  holdings: PortfolioHolding[];
  ranking?: { ticker: string; score: number }[];
  commentary?: string;
}

export const fetchPortfolioSnapshot = async (
  maxPositions = 5,
  refresh = false,
): Promise<PortfolioSnapshot> => {
  const response = await api.get('/portfolio/snapshot', {
    params: { max_positions: maxPositions, refresh: refresh ? 1 : undefined },
  });
  return response.data;
};

export const fetchWatchlist = async (): Promise<WatchlistItem[]> => {
  const response = await api.get('/watchlist');
  return response.data.map((item: any) => ({
    ...item,
    price: item.price ?? null,
    change: item.change ?? null,
  }));
};

export const fetchWatchlistQuotes = async (): Promise<WatchlistQuote[]> => {
  const response = await api.get('/watchlist/quotes');
  return response.data;
};

export const getAllPatterns = async (
  ticker?: string,
  limit = 200,
  interval?: string,
): Promise<SavedPattern[]> => {
  const response = await api.get('/patterns', { params: { ticker, limit, interval } });
  return response.data;
};

export const getPatternsSummary = async (
  ticker?: string,
  interval?: string,
): Promise<PatternsSummary> => {
  const response = await api.get('/patterns/summary', { params: { ticker, interval } });
  return response.data;
};

export const deletePattern = async (id: number) => {
  const response = await api.delete(`/pattern/${id}`);
  return response.data;
};

export const updatePattern = async (
  id: number,
  data: { name?: string; time?: string; signal?: string },
) => {
  const response = await api.put(`/pattern/${id}`, data);
  return response.data;
};

export interface ChartImage {
  pattern: string;
  ticker: string;
  date: string;
  filename: string;
  family: string;
  url: string;
}

export const fetchChartList = async (params?: {
  family?: string;
  ticker?: string;
  pattern?: string;
}): Promise<ChartImage[]> => {
  const response = await api.get('/charts', { params });
  return response.data;
};

// ── Layer 3 Commentary ──────────────────────────────────────────────────────
export interface CommentaryResult {
  ticker: string;
  verdict: 'Positive' | 'Neutral' | 'Negative';
  confidence: number;
  analysis: string;
  prediction?: string;
  source: 'groq' | 'ollama' | 'cache' | 'fallback' | 'error' | 'groq_debate' | 'ollama_debate' | 'research_debate';
  debate?: {
    bull_case?: string;
    bear_case?: string;
    bull_rebuttal?: string;
    manager_decision?: string;
    key_risks?: string[];
    key_catalysts?: string[];
  };
  error?: 'insufficient_credits' | 'subscription_required';
  required?: number;
  balance?: number;
}

export const fetchCommentary = async (
  ticker: string,
  lang = 'en',
  force = false,
): Promise<CommentaryResult> => {
  const response = await api.get('/commentary', { params: { ticker, lang, ...(force && { force: 'true' }) } });
  return response.data as CommentaryResult;
};

export type DeepReportStreamEvent =
  | {
    type: 'status';
    stage?: string;
    message: string;
    credits_charged?: number;
    evidence?: Record<string, unknown>;
  }
  | {
    type: 'message';
    role: 'bull' | 'bear' | 'manager';
    title: string;
    content: string;
  }
  | {
    type: 'final';
    role: 'manager';
    title: string;
    content: string;
    result: CommentaryResult;
  }
  | {
    type: 'done';
    message: string;
  }
  | {
    type: 'error';
    error?: 'insufficient_credits' | 'subscription_required' | 'generation_failed' | 'internal_error' | string;
    required?: number;
    balance?: number;
    message: string;
  };

const parseSsePayloads = (buffer: string): { payloads: DeepReportStreamEvent[]; rest: string } => {
  const parts = buffer.split(/\n\n/);
  const rest = parts.pop() ?? '';
  const payloads = parts
    .map((part) => part
      .split(/\n/)
      .filter((line) => line.startsWith('data:'))
      .map((line) => line.slice(5).trim())
      .join('\n'))
    .filter(Boolean)
    .map((raw) => JSON.parse(raw) as DeepReportStreamEvent);
  return { payloads, rest };
};

export const streamDeepReport = async (
  ticker: string,
  lang: string,
  onEvent: (event: DeepReportStreamEvent) => void,
): Promise<CommentaryResult | null> => {
  const accessToken = localStorage.getItem('safeguardAccessToken');
  const demoEmail = localStorage.getItem('safeguardDemoUserEmail') || 'demo@safeguard.local';
  const requestKey = `deep_report:${ticker}:${Date.now()}:${Math.random().toString(36).slice(2)}`;
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
  };
  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`;
  } else {
    headers['X-Demo-User-Email'] = demoEmail;
  }
  const response = await fetch('/api/deep-report/stream', {
    method: 'POST',
    headers,
    body: JSON.stringify({ ticker, lang, request_key: requestKey }),
  });
  if (!response.ok || !response.body) {
    throw new Error(`Deep report stream failed with status ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let finalResult: CommentaryResult | null = null;

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parsed = parseSsePayloads(buffer);
    buffer = parsed.rest;
    for (const event of parsed.payloads) {
      onEvent(event);
      if (event.type === 'final') {
        finalResult = event.result;
      }
    }
  }

  if (buffer.trim()) {
    const parsed = parseSsePayloads(`${buffer}\n\n`);
    for (const event of parsed.payloads) {
      onEvent(event);
      if (event.type === 'final') {
        finalResult = event.result;
      }
    }
  }

  return finalResult;
};

// ── Financial Events ──────────────────────────────────────────────────────
export interface EarningsEvent {
  type?: 'earnings';
  symbol: string;
  company_name: string;
  report_date: string;
  eps_estimate: number;
}

export interface EconomicEvent {
  type?: 'economic';
  title: string;
  country: string;
  event_date: string;
  importance: 'Low' | 'Medium' | 'High';
}

export interface FinancialEventsResponse {
  earnings: EarningsEvent[];
  economic: EconomicEvent[];
}

export type FinancialEvent = EarningsEvent | EconomicEvent;

export interface FundamentalsMetrics {
  symbol: string;
  company_name?: string | null;
  sector?: string | null;
  industry?: string | null;
  description?: string | null;
  market_cap?: number | null;
  pe_ratio?: number | null;
  eps?: number | null;
  roe?: number | null;
  profit_margin?: number | null;
  operating_margin?: number | null;
  revenue_growth?: number | null;
  analyst_target_price?: number | null;
  debt_to_equity?: number | null;
  current_ratio?: number | null;
  free_cash_flow?: number | null;
  source?: string | null;
}


export const fetchFundamentalsMetrics = async (
  symbol: string,
): Promise<FundamentalsMetrics | null> => {
  if (!symbol) return null;

  try {
    const response = await api.get('/metrics', {
      params: { symbol },
    });

    return response.data as FundamentalsMetrics;
  } catch (err: any) {
    if (err?.response?.status === 404) return null;
    throw err;
  }
};

export interface FundamentalsReportSummary {
  report_id: number;
  symbol: string;
  report_type: string;
  fiscal_year?: number | null;
  filing_date?: string | null;
  report_url?: string | null;
  source?: string | null;
  business_summary?: string | null;
  risk_summary?: string | null;
  mda_summary?: string | null;
  qualitative_risk_score?: number | null;
  model_name?: string | null;
  updated_at?: string | null;
  cached?: boolean;
}

export const fetchFundamentalsReportSummary = async (
  symbol: string,
  reportType = '10-K',
): Promise<FundamentalsReportSummary | null> => {
  if (!symbol) return null;

  try {
    const response = await api.get('/report-summary', {
      params: {
        symbol,
        report_type: reportType,
      },
    });

    return response.data as FundamentalsReportSummary;
  } catch (err: any) {
    if (err?.response?.status === 404) return null;
    throw err;
  }
};

export const generateFundamentalsReportSummary = async (
  symbol: string,
  reportType = '10-K',
): Promise<FundamentalsReportSummary | null> => {
  if (!symbol) return null;

  try {
    const response = await api.post('/report-summary/generate', null, {
      params: {
        symbol,
        report_type: reportType,
      },
    });

    return response.data as FundamentalsReportSummary;
  } catch (err: any) {
    if (err?.response?.status === 404) return null;
    throw err;
  }
};

export const fetchFinancialEvents = async (type: 'all' | 'earnings' | 'economic' = 'all'): Promise<FinancialEvent[]> => {
  const response = await api.get('/events', { params: { type } });
  return response.data;
};



export const fetchFinancialEventsCalendar = async (
  symbol?: string,
  fromDate?: string,
  toDate?: string
): Promise<FinancialEventsResponse> => {
  const params: Record<string, string> = {};

  if (symbol) params.symbol = symbol;
  if (fromDate) params.from = fromDate;
  if (toDate) params.to = toDate;

  const response = await api.get('/financial-events', {
    params
  });

  return response.data;
};







// ── Ensemble model performance ────────────────────────────────────────────────

export interface FactorIC {
  context: number | null;
  ensemble: number | null;
  fundamentals: number | null;
  sentiment: number | null;
  news: number | null;
  social: number | null;
}

export interface ModelPerformance {
  interval: string;
  n_test_samples: number;
  holdout_f1: number;
  sharpe: number | null;
  win_rate: number | null;
  avg_return_trade: number | null;
  bh_avg_return: number;
  n_trades: number;
  n_long: number;
  n_short: number;
  portfolio_eval?: {
    sharpe: number | null;
    win_rate: number | null;
    total_return: number | null;
    max_drawdown: number | null;
    avg_period_return: number | null;
    exposure: number | null;
    turnover: number | null;
    periods: number;
    n_trades: number;
    max_positions: number;
    holding_bars: number;
    cost_bps: number;
  };
  factor_ic: FactorIC;
  factor_icir: FactorIC;
  factor_significant: Record<string, boolean>;
  factor_order?: string[];
}

export const fetchModelPerformance = async (
  interval: '1h' | '1d' | '1wk',
): Promise<ModelPerformance | null> => {
  try {
    const response = await api.get('/ensemble/performance', { params: { interval } });
    return response.data as ModelPerformance;
  } catch {
    return null;
  }
};

export const ensureMultiTimeframeDetection = async (
  symbol: string,
): Promise<{
  symbol: string;
  status: 'ready' | 'refreshing';
  interval_status: Record<string, boolean>;
  jobs: Record<string, string>;
  cached: DetectionResult | null;
}> => {
  const { data } = await api.post('/detection/multitimeframe/ensure', { symbol });
  return data;
};

export const getDetectionJobStatus = async (
  jobId: string,
  lang = 'en',
): Promise<any> => {
  const { data } = await api.get(`/run-detection/status/${jobId}`, { params: { lang } });
  return data;
};

export default api;
