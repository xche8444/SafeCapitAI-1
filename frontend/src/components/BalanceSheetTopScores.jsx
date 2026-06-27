import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { AlertTriangle, ArrowUpRight, Building2, RefreshCw } from 'lucide-react';
import { Link } from 'react-router-dom';
import { getApiBaseUrl, joinUrl } from '../services/apiBaseUrl';

const TOP_SCORE_LIMIT = 10;
const CURRENT_YEAR = 2026;

const formatAssets = (value) => {
  const numericValue = Number(value);
  if (!Number.isFinite(numericValue)) return 'N/A';
  return `$${numericValue.toFixed(numericValue >= 100 ? 0 : 1)}B`;
};

const getRiskBadgeClasses = (score) => {
  if (score >= 80) return 'border-red-500/35 bg-red-500/10 text-red-300';
  if (score >= 60) return 'border-amber-500/35 bg-amber-500/10 text-amber-300';
  return 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300';
};

const normalizeCompany = (company) => {
  const snapshot = company?.snapshot || {};
  const score = Number(snapshot.fragilityScore ?? snapshot.fragility ?? 0);

  return {
    id: company?.id,
    name: company?.name || 'Unknown company',
    ticker: company?.stockCode || company?.id || '',
    country: company?.country || company?.countryId || 'Unknown',
    sector: company?.sector || 'Unclassified',
    riskLevel: company?.riskLevel || 'Unscored',
    score: Number.isFinite(score) ? score : 0,
    confidence: Number(snapshot.confidenceScore ?? snapshot.confidence ?? 0),
    assets: snapshot.assets,
  };
};

export default function BalanceSheetTopScores() {
  const [companies, setCompanies] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');

  const loadCompanies = useCallback(async (signal) => {
    setIsLoading(true);
    setError('');

    try {
      const query = new URLSearchParams({
        year: String(CURRENT_YEAR),
        search: '',
        sector: 'All Industries',
        asset: 'All Sizes',
        fragilityMin: '0',
        confidenceMin: '0',
        riskLevel: 'All Risk Levels',
        sort: 'fragility_desc',
        limit: String(TOP_SCORE_LIMIT),
        language: 'en',
      });
      const response = await fetch(joinUrl(getApiBaseUrl(), `/api/companies?${query.toString()}`), { signal });

      if (!response.ok) {
        throw new Error(`Request failed: ${response.status}`);
      }

      const payload = await response.json();
      const rows = Array.isArray(payload?.data) ? payload.data : [];
      setCompanies(rows.map(normalizeCompany));
    } catch (err) {
      if (err?.name === 'AbortError') return;
      setError(err?.message || 'Unable to load balance sheet scores.');
      setCompanies([]);
    } finally {
      if (!signal?.aborted) setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadCompanies(controller.signal);
    return () => controller.abort();
  }, [loadCompanies]);

  const topScore = useMemo(() => {
    return companies.reduce((max, company) => Math.max(max, company.score), 0);
  }, [companies]);

  return (
    <section className="bg-card border border-border rounded-xl overflow-hidden">
      <div className="px-5 py-4 border-b border-border bg-muted/30 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase text-muted-foreground">
            <Building2 className="h-4 w-4 text-cyan-400" aria-hidden="true" />
            <span>Balance Sheet</span>
          </div>
          <h2 className="mt-1 pb-0 text-lg font-semibold text-foreground">Analysis Score Top 10 Companies</h2>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => loadCompanies()}
            className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-border bg-background text-muted-foreground transition hover:text-foreground"
            aria-label="Refresh balance sheet top scores"
            title="Refresh"
            disabled={isLoading}
          >
            <RefreshCw className={`h-4 w-4 ${isLoading ? 'animate-spin' : ''}`} aria-hidden="true" />
          </button>
          <Link
            to="/analysis/balance-sheet"
            className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-border bg-background text-muted-foreground transition hover:text-foreground"
            aria-label="Open balance sheet analysis"
            title="Open balance sheet analysis"
          >
            <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
      </div>

      <div className="p-4">
        {isLoading ? (
          <div className="grid gap-3">
            {Array.from({ length: 5 }).map((_, index) => (
              <div key={index} className="h-14 animate-pulse rounded-lg bg-muted/50" />
            ))}
          </div>
        ) : error ? (
          <div className="flex items-start gap-3 rounded-lg border border-amber-500/30 bg-amber-500/10 p-4 text-sm text-amber-200">
            <AlertTriangle className="mt-0.5 h-4 w-4 flex-shrink-0" aria-hidden="true" />
            <div>
              <p className="m-0 font-medium">Balance sheet scores unavailable</p>
              <p className="m-0 text-amber-200/80">{error}</p>
            </div>
          </div>
        ) : companies.length === 0 ? (
          <div className="rounded-lg border border-border bg-muted/20 p-4 text-sm text-muted-foreground">
            No balance sheet score data available.
          </div>
        ) : (
          <div className="grid gap-3">
            {companies.map((company, index) => {
              const barWidth = topScore > 0 ? Math.max(6, Math.round((company.score / topScore) * 100)) : 0;

              return (
                <div
                  key={`${company.id || company.ticker}-${index}`}
                  className="rounded-lg border border-border bg-background/60 p-3"
                >
                  <div className="flex items-start gap-3">
                    <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-md border border-border bg-muted text-xs font-semibold text-foreground">
                      {index + 1}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                        <div className="min-w-0">
                          <div className="truncate text-sm font-semibold text-foreground">{company.name}</div>
                          <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
                            <span>{company.ticker}</span>
                            <span>{company.country}</span>
                            <span className="truncate">{company.sector}</span>
                          </div>
                        </div>
                        <div className="flex flex-wrap items-center gap-2 sm:justify-end">
                          <span className={`rounded-md border px-2 py-1 text-xs font-semibold ${getRiskBadgeClasses(company.score)}`}>
                            {company.score}
                          </span>
                          <span className="rounded-md border border-border bg-muted/30 px-2 py-1 text-xs text-muted-foreground">
                            Assets {formatAssets(company.assets)}
                          </span>
                        </div>
                      </div>
                      <div className="mt-3 h-2 overflow-hidden rounded-full bg-muted">
                        <div
                          className="h-full rounded-full bg-cyan-400"
                          style={{ width: `${barWidth}%` }}
                        />
                      </div>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}
