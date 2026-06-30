import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, ArrowRight, BarChart3, ShieldCheck } from 'lucide-react';
import {
  fetchHomepageOpportunitySets,
  homepageOpportunities,
} from '../data/homepageOpportunities';
import { buildAnalysisRoute } from '../components/landing/landingChatRouting';

const categoryTone = {
  crypto: 'border-cyan-300/25 bg-cyan-300/10 text-cyan-100',
  stock: 'border-emerald-300/25 bg-emerald-300/10 text-emerald-100',
  forex: 'border-sky-300/25 bg-sky-300/10 text-sky-100',
  futures: 'border-amber-300/25 bg-amber-300/10 text-amber-100',
};

function ScoreBar({ value }) {
  const width = Math.max(0, Math.min(100, Number(value) || 0));

  return (
    <div className="h-2 overflow-hidden rounded-full bg-white/10">
      <div
        className="h-full rounded-full bg-gradient-to-r from-cyan-300 via-emerald-300 to-amber-200"
        style={{ width: `${width}%` }}
      />
    </div>
  );
}

function OpportunityRow({ item }) {
  const ticker = item.ticker || item.symbol;
  const assetType = item.assetType || item.type || item.category || 'Asset';

  return (
    <Link
      to={buildAnalysisRoute(item)}
      className="group grid gap-4 rounded-2xl border border-white/10 bg-white/[0.045] p-4 transition hover:border-cyan-200/40 hover:bg-white/[0.07] md:grid-cols-[72px_1.2fr_1fr_1fr_42px] md:items-center"
    >
      <div className="flex items-center gap-3 md:block">
        <div className="flex h-12 w-12 items-center justify-center rounded-2xl border border-white/[0.12] bg-white/[0.07] text-lg font-black text-white">
          {item.rank}
        </div>
        <div className="md:hidden">
          <div className="text-lg font-black">{item.name}</div>
          <div className="font-mono text-xs text-white/[0.48]">{ticker}</div>
        </div>
      </div>

      <div className="hidden md:block">
        <div className="text-lg font-black">{item.name}</div>
        <div className="mt-1 font-mono text-xs text-white/[0.48]">{ticker}</div>
      </div>

      <div>
        <span className={`inline-flex rounded-full border px-3 py-1 text-xs font-bold ${categoryTone[item.category] || categoryTone.stock}`}>
          {assetType}
        </span>
        <div className="mt-2 text-sm text-white/[0.62]">{item.label || 'High Potential'}</div>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div>
          <div className="mb-1 flex items-center justify-between text-xs text-white/[0.48]">
            <span>AI Score</span>
            <span>{item.aiScore}/100</span>
          </div>
          <ScoreBar value={item.aiScore} />
        </div>
        <div>
          <div className="mb-1 flex items-center justify-between text-xs text-white/[0.48]">
            <span>Confidence</span>
            <span>{item.confidenceScore}/100</span>
          </div>
          <ScoreBar value={item.confidenceScore} />
        </div>
      </div>

      <div className="hidden h-10 w-10 items-center justify-center rounded-full border border-white/[0.12] bg-white/[0.06] text-white transition group-hover:border-cyan-200/[0.45] group-hover:text-cyan-100 md:flex">
        <ArrowRight size={17} aria-hidden="true" />
      </div>
    </Link>
  );
}

export default function HomepageOpportunitiesPage({
  initialOpportunities = homepageOpportunities,
  loadLive = true,
}) {
  const [opportunities, setOpportunities] = useState(initialOpportunities);

  useEffect(() => {
    if (!loadLive) return undefined;
    let active = true;

    fetchHomepageOpportunitySets()
      .then(({ top20 }) => {
        if (active && top20?.length) {
          setOpportunities(top20);
        }
      })
      .catch(() => {
        if (active) {
          setOpportunities(initialOpportunities);
        }
      });

    return () => {
      active = false;
    };
  }, [initialOpportunities, loadLive]);

  return (
    <div className="mx-auto w-full max-w-7xl">
      <div className="overflow-hidden rounded-[28px] border border-white/10 bg-[#07111f] text-white shadow-[0_30px_110px_rgba(2,8,23,0.36)]">
        <div className="relative border-b border-white/10 bg-[radial-gradient(circle_at_20%_10%,rgba(34,211,238,0.28),transparent_34%),radial-gradient(circle_at_80%_0%,rgba(250,204,21,0.16),transparent_30%),linear-gradient(135deg,#10213a,#07111f_58%,#0b1724)] px-5 py-8 sm:px-8 lg:px-10">
          <Link
            to="/"
            className="mb-6 inline-flex h-10 items-center gap-2 rounded-full border border-white/15 bg-white/[0.07] px-4 text-sm font-bold text-white/80 transition hover:bg-white/[0.12] hover:text-white"
          >
            <ArrowLeft size={16} aria-hidden="true" />
            Home
          </Link>
          <div className="max-w-3xl">
            <div className="inline-flex items-center gap-2 rounded-full border border-cyan-200/25 bg-white/[0.08] px-3 py-1 text-xs font-bold uppercase tracking-[0.18em] text-cyan-100">
              <BarChart3 size={14} aria-hidden="true" />
              Personalised Top 20
            </div>
            <h1 className="mt-5 text-3xl font-black tracking-tight sm:text-5xl">AI Top Opportunities</h1>
            <p className="mt-4 text-sm leading-6 text-white/70 sm:text-base">
              A complete research queue ranked from market, technical, sentiment, momentum, and confidence signals. Select any asset to open its technical analysis page.
            </p>
          </div>
        </div>

        <div className="grid gap-4 px-4 py-5 sm:px-6 lg:px-8">
          {opportunities.slice(0, 20).map((item) => (
            <OpportunityRow key={`${item.category}-${item.ticker || item.symbol}`} item={item} />
          ))}
        </div>

        <div className="border-t border-white/10 bg-white/[0.035] px-5 py-5 sm:px-8">
          <div className="flex max-w-4xl items-start gap-3 text-sm leading-6 text-white/64">
            <ShieldCheck size={18} className="mt-1 shrink-0 text-cyan-100" aria-hidden="true" />
            <p>
              SafeCapitAI provides informational research tools only. These rankings are for research prioritisation and are not a recommendation to buy, sell, or hold any asset.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
