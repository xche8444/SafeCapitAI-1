import { useEffect, useMemo, useState } from 'react';
import DashboardCard from './DashboardCard';
import { useTranslation } from 'react-i18next';
import SentimentGauge from './SentimentGauge';
import {
  fetchFundamentalsMetrics,
  fetchFundamentalsReportSummary,
  type FundamentalsMetrics,
  type FundamentalsReportSummary,
} from '../services/api';

interface FundamentalsPanelProps {
  isDark: boolean;
  selectedSymbol: string;
}

/* Unused — disabled to unblock build (TS noUnusedLocals). Remove in Phase 1 cleanup.
const pad2 = (n: number) => String(n).padStart(2, '0');

const ymdFromLocalDate = (date: Date) => {
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`;
};
*/

// Parse "YYYY-MM-DD" as local midnight (never via UTC/ISO conversion).
const parseYMDToLocalDate = (ymd: string): Date | null => {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(ymd);
  if (!match) return null;

  const year = Number(match[1]);
  const month = Number(match[2]); // 1-12
  const day = Number(match[3]);

  const date = new Date(year, month - 1, day, 0, 0, 0, 0);
  // Validate (Date will normalize invalid inputs).
  if (date.getFullYear() !== year || date.getMonth() !== month - 1 || date.getDate() !== day) return null;

  return date;
};

const normalizeTicker = (ticker: string) => {
  if (!ticker) return '';
  // Normalize whitespace/case and strip non-ticker characters (keeps A-Z, 0-9, '.' and '-' for cases like "BRK-B").
  return ticker.trim().toUpperCase().replace(/[^A-Z0-9.\-]/g, '');
};

/* Unused — disabled to unblock build (TS noUnusedLocals). Remove in Phase 1 cleanup.
const formatEpsEstimate = (eps: number) => {
  if (typeof eps !== 'number' || Number.isNaN(eps)) return String(eps ?? '');
  return eps.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
};
*/

const formatMetricValue = (value?: number | string | null, options?: Intl.NumberFormatOptions) => {
  if (value === null || value === undefined || value === '') return 'N/A';

  if (typeof value === 'number') {
    if (Number.isNaN(value)) return 'N/A';
    return value.toLocaleString('en-US', options);
  }

  return value;
};

const formatLargeNumber = (value?: number | null) => {
  if (value === null || value === undefined || Number.isNaN(value)) return 'N/A';

  if (Math.abs(value) >= 1_000_000_000_000) {
    return `$${(value / 1_000_000_000_000).toFixed(2)}T`;
  }

  if (Math.abs(value) >= 1_000_000_000) {
    return `$${(value / 1_000_000_000).toFixed(2)}B`;
  }

  if (Math.abs(value) >= 1_000_000) {
    return `$${(value / 1_000_000).toFixed(2)}M`;
  }

  return `$${value.toLocaleString('en-US')}`;
};

const formatPercentMetric = (value?: number | null) => {
  if (value === null || value === undefined || Number.isNaN(value)) return 'N/A';
  return `${(value * 100).toFixed(2)}%`;
};


const FundamentalsPanel = ({ isDark, selectedSymbol }: FundamentalsPanelProps) => {
  const { t, i18n } = useTranslation();
  const pTextMain = isDark ? "text-white" : "text-gray-900";
  const pTextSub = isDark ? "text-gray-400" : "text-gray-500";
  const pGradCard = isDark ? "bg-gradient-to-r from-[#1A2035] to-[#141A2D] border-[#2A3150]" : "bg-gradient-to-r from-blue-50 to-white border-blue-100";
  const [metrics, setMetrics] = useState<FundamentalsMetrics | null>(null);
  const [metricsLoading, setMetricsLoading] = useState(false);
  const [metricsError, setMetricsError] = useState<string | null>(null);
  const [reportSummary, setReportSummary] = useState<FundamentalsReportSummary | null>(null);
  const [reportSummaryLoading, setReportSummaryLoading] = useState(false);
  const [reportSummaryError, setReportSummaryError] = useState<string | null>(null);
  const reportSummaryGenerating = false;
  useEffect(() => {
    const loadReportSummary = async () => {
      const symbol = normalizeTicker(selectedSymbol);
      if (!symbol) {
        setReportSummary(null);
        return;
      }

      try {
        setReportSummaryLoading(true);
        setReportSummaryError(null);
        const data = await fetchFundamentalsReportSummary(symbol, '10-K');
        setReportSummary(data);
      } catch (err) {
        console.error('Failed to load report summary:', err);
        setReportSummary(null);
        setReportSummaryError('Failed to load company report summary');
      } finally {
        setReportSummaryLoading(false);
      }
    };

    loadReportSummary();
  }, [selectedSymbol]);
  useEffect(() => {
    const loadMetrics = async () => {
      const symbol = normalizeTicker(selectedSymbol);
      if (!symbol) {
        setMetrics(null);
        return;
      }

      try {
        setMetricsLoading(true);
        setMetricsError(null);
        const data = await fetchFundamentalsMetrics(symbol);
        setMetrics(data);
      } catch (err) {
        console.error('Failed to load fundamentals metrics:', err);
        setMetrics(null);
        setMetricsError('Failed to load fundamentals metrics');
      } finally {
        setMetricsLoading(false);
      }
    };

    loadMetrics();
  }, [selectedSymbol]);



  const formatDate = (dateStr: string) => {
    const d = parseYMDToLocalDate(dateStr);
    if (!d) return dateStr;
    return d.toLocaleDateString(i18n.language, { month: 'short', day: 'numeric', year: 'numeric' });
  };



  const keyFundamentalMetrics = useMemo(
    () => [
      [t('P/E Ratio'), formatMetricValue(metrics?.pe_ratio, { maximumFractionDigits: 2 })],
      [t('EPS'), metrics?.eps === null || metrics?.eps === undefined ? 'N/A' : `$${formatMetricValue(metrics.eps, { maximumFractionDigits: 2 })}`],
      [t('ROE'), formatPercentMetric(metrics?.roe)],
      [t('Debt-to-Equity'), formatMetricValue(metrics?.debt_to_equity, { maximumFractionDigits: 2 })],
      [t('Current Ratio'), formatMetricValue(metrics?.current_ratio, { maximumFractionDigits: 2 })],
      [t('Revenue Growth'), formatPercentMetric(metrics?.revenue_growth)],
      [t('Free Cash Flow'), formatLargeNumber(metrics?.free_cash_flow)],
      [t('Market Cap'), formatLargeNumber(metrics?.market_cap)],
    ],
    [metrics, t]
  );

  const scoreData = useMemo(() => {
    const clampScore = (value: number) => Math.max(0, Math.min(10, value));

    const formatScore = (value: number | null) => (value === null ? 'N/A' : `${(value * 10).toFixed(0)}`);

    const profitabilityScore = (() => {
      if (!metrics) return null;

      let total = 0;
      let count = 0;

      if (metrics.pe_ratio !== null && metrics.pe_ratio !== undefined && metrics.pe_ratio > 0) {
        const pe = metrics.pe_ratio;
        total += pe <= 20 ? 8.5 : pe <= 30 ? 7 : pe <= 45 ? 5.5 : 4;
        count++;
      }

      if (metrics.profit_margin !== null && metrics.profit_margin !== undefined) {
        total += clampScore(metrics.profit_margin * 25);
        count++;
      }

      if (metrics.operating_margin !== null && metrics.operating_margin !== undefined) {
        total += clampScore(metrics.operating_margin * 22);
        count++;
      }

      if (metrics.roe !== null && metrics.roe !== undefined) {
        total += clampScore(metrics.roe * 6);
        count++;
      }

      if (metrics.eps !== null && metrics.eps !== undefined && metrics.eps > 0) {
        total += 7;
        count++;
      }

      return count > 0 ? total / count : null;
    })();

    const financialHealthScore = (() => {
      if (!metrics) return null;

      let total = 0;
      let count = 0;

      if (metrics.current_ratio !== null && metrics.current_ratio !== undefined) {
        const ratio = metrics.current_ratio;
        total += ratio >= 1.5 ? 8.5 : ratio >= 1 ? 7 : ratio >= 0.7 ? 5.5 : 4;
        count++;
      }

      if (metrics.debt_to_equity !== null && metrics.debt_to_equity !== undefined) {
        const debt = metrics.debt_to_equity;
        total += debt <= 0.8 ? 8.5 : debt <= 1.5 ? 7 : debt <= 2.5 ? 5.5 : 4;
        count++;
      }

      if (metrics.free_cash_flow !== null && metrics.free_cash_flow !== undefined) {
        total += metrics.free_cash_flow > 0 ? 8 : 4;
        count++;
      }

      if (metrics.market_cap !== null && metrics.market_cap !== undefined) {
        total += metrics.market_cap >= 100_000_000_000 ? 8 : metrics.market_cap >= 10_000_000_000 ? 6.5 : 5;
        count++;
      }

      return count > 0 ? total / count : null;
    })();

    const growthScore = (() => {
      if (!metrics) return null;

      let total = 0;
      let count = 0;

      if (metrics.revenue_growth !== null && metrics.revenue_growth !== undefined) {
        const growth = metrics.revenue_growth;
        total += growth >= 0.2 ? 9 : growth >= 0.1 ? 7.5 : growth >= 0.03 ? 6 : growth >= 0 ? 5 : 3.5;
        count++;
      }

      if (metrics.analyst_target_price !== null && metrics.analyst_target_price !== undefined) {
        total += 6;
        count++;
      }

      return count > 0 ? total / count : null;
    })();



    const rawQualitativeRiskScore = (() => {
      if (
        reportSummary?.qualitative_risk_score === null ||
        reportSummary?.qualitative_risk_score === undefined
      ) {
        return null;
      }

      return clampScore(reportSummary.qualitative_risk_score);
    })();

    // only used internally for final score calculation
    const qualitativeRiskAdjustedScore =
      rawQualitativeRiskScore !== null
        ? clampScore(10 - rawQualitativeRiskScore)
        : null;



    const weightedParts = [
      profitabilityScore !== null ? { value: profitabilityScore, weight: 0.35 } : null,
      financialHealthScore !== null ? { value: financialHealthScore, weight: 0.25 } : null,
      growthScore !== null ? { value: growthScore, weight: 0.2 } : null,
      qualitativeRiskAdjustedScore !== null ? { value: qualitativeRiskAdjustedScore, weight: 0.2 } : null,
    ].filter(Boolean) as { value: number; weight: number }[];

    const finalScore = weightedParts.length
      ? weightedParts.reduce((sum, item) => sum + item.value * item.weight, 0) /
        weightedParts.reduce((sum, item) => sum + item.weight, 0)
      : null;

    const finalLabel = finalScore === null ? 'Not enough data' : finalScore >= 7.5 ? 'Strong' : finalScore >= 5.5 ? 'Moderate' : 'Weak';

    return {
      items: [
        [t('Profitability'), formatScore(profitabilityScore)],
        [t('Financial Health'), formatScore(financialHealthScore)],
        [t('Growth'), formatScore(growthScore)],
        [t('Report Health'), formatScore(qualitativeRiskAdjustedScore)],
      ],
      finalScore,
      finalLabel,
    };
  }, [metrics, reportSummary, t]);



  return (
    <DashboardCard title={t('Fundamentals')} isDark={isDark}>
      <div className="space-y-4">

          {/* Score */}
          <div className={`${pGradCard} border rounded-xl p-5 shadow-lg relative overflow-hidden`}>
            <div className="absolute top-0 right-0 w-32 h-32 bg-emerald-500/10 rounded-full blur-3xl"></div>
            <div className={`${pTextSub} text-xs font-bold tracking-widest mb-1`}>{t("TOTAL SCORE")}</div>
            <div className="flex justify-between items-end relative z-10">
              <div className={`text-3xl font-black ${pTextMain}`}>
                {scoreData.finalScore !== null ? (scoreData.finalScore * 10).toFixed(0) : "N/A"}
              </div>
            </div>
            
            <SentimentGauge score={scoreData.finalScore !== null ? scoreData.finalScore / 10 : 0} isDark={isDark} labels={[t('WEAK'), t('MODERATE'), t('STRONG')]} />
            
            <div className={`mt-5 pt-4 border-t ${isDark ? 'border-[#2A3150]/60' : 'border-blue-100/50'} relative z-10`}>
              <div className="grid grid-cols-2 gap-3">
                {scoreData.items.map(([label, value]) => (
                  <div key={label}>
                    <div className={`text-[10px] uppercase font-bold tracking-wider ${pTextSub}`}>
                      {label}
                    </div>
                    <div className={`text-sm font-semibold mt-0.5 ${pTextMain}`}>
                      {value}
                    </div>
                  </div>
                ))}
              </div>
              <div className={`mt-3 text-[10px] ${pTextSub}`}>
                {t('Final score combines real API-based financial metrics with the latest AI-generated report risk analysis.')}
              </div>
            </div>
          </div>

          {/* Key Metrics */}
          <div
            className={`p-4 rounded-lg border ${
              isDark
                ? 'bg-[#1A1F2E] border-[#2A3150]/60'
                : 'bg-white border-gray-200'
            }`}
          >
            <h4 className={`text-sm font-semibold mb-3 ${isDark ? 'text-white' : 'text-gray-900'}`}>
              {t('Key Fundamental Metrics')}
            </h4>

            {metricsLoading && (
              <div className={`text-xs mb-3 ${isDark ? 'text-gray-500' : 'text-gray-500'}`}>
                Loading real fundamentals metrics...
              </div>
            )}
            {metricsError && (
              <div className={`text-xs mb-3 ${isDark ? 'text-red-400' : 'text-red-600'}`}>
                {metricsError}
              </div>
            )}
            {!metricsLoading && !metrics && !metricsError && (
              <div className={`text-xs mb-3 ${isDark ? 'text-gray-500' : 'text-gray-500'}`}>
                No fundamentals metrics available from configured data sources.
              </div>
            )}
            <div className="grid grid-cols-2 gap-3">
              {keyFundamentalMetrics.map(([label, value]) => (
                <div
                  key={label}
                  className={`p-3 rounded-lg ${isDark ? 'bg-[#0F1419]' : 'bg-gray-50'}`}
                >
                  <div className={`text-[11px] ${isDark ? 'text-gray-500' : 'text-gray-500'}`}>
                    {label}
                  </div>
                  <div className={`text-sm font-semibold mt-1 ${isDark ? 'text-gray-200' : 'text-gray-900'}`}>
                    {value}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Overview */}
          <div
            className={`p-4 rounded-lg border ${
              isDark
                ? 'bg-[#1A1F2E] border-[#2A3150]/60'
                : 'bg-white border-gray-200'
            }`}
          >
            <div className={`text-sm font-semibold ${isDark ? 'text-white' : 'text-gray-900'}`}>
              {metrics?.company_name || normalizeTicker(selectedSymbol)} {t('Fundamentals Overview')}
            </div>
            <p className={`text-xs mt-2 leading-relaxed ${isDark ? 'text-gray-400' : 'text-gray-600'}`}>
              {
                metrics?.sector && metrics?.industry
                  ? `${metrics.sector} · ${metrics.industry}`
                  : metrics?.sector
                  ? metrics.sector
                  : metrics?.industry
                  ? metrics.industry
                  : 'This section evaluates the selected company using financial ratios, company reports, and qualitative business information.'
              }
            </p>
            {true && (
              <p className={`text-xs mt-2 leading-relaxed ${isDark ? 'text-gray-500' : 'text-gray-500'}`}>
                {t('company_overview_dummy')}
              </p>
            )}

          </div>

          {/* Report Summary */}
          <div
            onClick={() => {
              if (reportSummary?.report_url) {
                window.open(reportSummary.report_url, '_blank', 'noopener,noreferrer');
              }
            }}
            className={`p-4 rounded-lg border ${reportSummary?.report_url ? 'cursor-pointer hover:border-blue-500/30 transition-colors' : ''} ${
              isDark
                ? 'bg-[#1A1F2E] border-[#2A3150]/60'
                : 'bg-white border-gray-200'
            }`}
          >
            <div className="flex items-start justify-between gap-3 mb-3">
              <div>
                <h4 className={`text-sm font-semibold ${isDark ? 'text-white' : 'text-gray-900'}`}>
                  {t('Company Report / White Paper Summary')}
                </h4>
                <div className={`text-[11px] mt-1 ${isDark ? 'text-gray-500' : 'text-gray-500'}`}>
                  {reportSummary
                    ? `${reportSummary.report_type}${reportSummary.fiscal_year ? ` · FY${reportSummary.fiscal_year}` : ''}${reportSummary.filing_date ? ` · Filed ${formatDate(reportSummary.filing_date)}` : ''}`
                    : 'Latest 10-K summary'}
                </div>
              </div>

              <div className="flex items-center gap-2">
                {reportSummary?.report_url && (
                  <button
                    type="button"
                    onClick={(e) => { e.stopPropagation(); window.open(reportSummary.report_url || '', '_blank', 'noopener,noreferrer'); }}
                    className={`text-[11px] whitespace-nowrap px-2 py-1 rounded border transition-colors ${
                      isDark
                        ? 'border-[#2A3150]/60 text-gray-300 hover:bg-[#2A3150]/50'
                        : 'border-gray-200 text-gray-600 hover:bg-gray-50'
                    }`}
                  >
                    {t('Open Report')}
                  </button>
                )}

              </div>
            </div>

            {(reportSummaryLoading || reportSummaryGenerating) && (
              <div className={`text-xs ${isDark ? 'text-gray-500' : 'text-gray-500'}`}>
                {reportSummaryGenerating ? t('Generating report summary from real SEC filing...') : t('Loading cached report summary...')}
              </div>
            )}

            {reportSummaryError && !reportSummary && (
              <div className={`text-xs ${isDark ? 'text-red-400' : 'text-red-600'}`}>
                {reportSummaryError}
              </div>
            )}
            {reportSummaryError && reportSummary && (
              <div className={`text-xs ${isDark ? 'text-amber-400' : 'text-amber-600'}`}>
                Refresh failed — showing cached data.
              </div>
            )}

            {!reportSummaryLoading && !reportSummaryGenerating && !reportSummary && !reportSummaryError && (
              <div className={`space-y-2 text-xs leading-relaxed ${isDark ? 'text-gray-400' : 'text-gray-600'}`}>
                <p>
                  No report summary has been generated yet for this company.
                </p>
                <p>
                  Click "Generate Summary" to analyze the latest SEC filing and create an AI-powered
                  business summary, risk analysis, and management insights.
                </p>
                <p>
                  Historical filings may be stored for reference, while the latest filing will be used
                  for the current fundamentals score.
                </p>
              </div>
            )}

            {reportSummary && (
              <div className={`space-y-3 text-xs leading-relaxed ${isDark ? 'text-gray-400' : 'text-gray-600'}`}>
                {true && (
                  <div>
                    <div className={`text-[11px] font-semibold mb-1 ${isDark ? 'text-gray-300' : 'text-gray-700'}`}>
                      {t('Business Summary')}
                    </div>
                    <p>{t('business_summary_dummy')}</p>
                  </div>
                )}

                {true && (
                  <div>
                    <div className={`text-[11px] font-semibold mb-1 ${isDark ? 'text-gray-300' : 'text-gray-700'}`}>
                      {t('Risk Factors')}
                    </div>
                    <p>{t('risk_factors_dummy')}</p>
                  </div>
                )}

                {true && (
                  <div>
                    <div className={`text-[11px] font-semibold mb-1 ${isDark ? 'text-gray-300' : 'text-gray-700'}`}>
                      {t('Management Discussion & Analysis')}
                    </div>
                    <p>{t('mda_summary_dummy')}</p>
                  </div>
                )}

                
              </div>
            )}
          </div>

        </div>
    </DashboardCard>
  );
};

export default FundamentalsPanel;
