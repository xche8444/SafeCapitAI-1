import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Bitcoin, ChevronLeft, ChevronRight, CircleDollarSign, Gem, Landmark, TrendingUp } from 'lucide-react';
import {
  fetchHomepageOpportunitySets,
  topHomepageOpportunities,
} from '../../data/homepageOpportunities';
import { buildAnalysisRoute } from './landingChatRouting';

const assetIconMap = {
  crypto: Bitcoin,
  stock: TrendingUp,
  forex: CircleDollarSign,
  futures: Gem,
};

const scoreTone = (score) => {
  if (score >= 88) return 'from-emerald-300 to-cyan-300 text-slate-950';
  if (score >= 82) return 'from-sky-300 to-indigo-300 text-slate-950';
  return 'from-amber-200 to-rose-200 text-slate-950';
};

const formatAssetType = (item) => item.assetType || item.type || item.category || 'Asset';

function ScoreTile({ label, value }) {
  const safeValue = Math.max(0, Math.min(100, Number(value) || 0));

  return (
    <div className="rounded-xl border border-white/[0.12] bg-slate-950/[0.28] p-3">
      <div className="text-xs text-white/[0.48]">{label}</div>
      <div className="mt-1 flex items-end gap-1">
        <span className="text-3xl font-black text-white">{safeValue}</span>
        <span className="pb-1 text-sm font-semibold text-white/[0.48]">/100</span>
      </div>
    </div>
  );
}

export function OpportunityCard({ item }) {
  const Icon = assetIconMap[item.category] || Landmark;
  const label = item.label || 'High Potential';

  return (
    <Link
      to={buildAnalysisRoute(item)}
      className="group flex h-full min-h-[236px] w-[82vw] shrink-0 flex-col justify-between rounded-2xl border border-white/[0.14] bg-white/[0.075] p-5 text-left shadow-[0_20px_70px_rgba(15,23,42,0.36)] backdrop-blur-xl transition hover:-translate-y-1 hover:border-cyan-200/50 hover:bg-white/[0.11] sm:w-[23rem]"
    >
      <div>
        <div className="flex items-start justify-between gap-4">
          <div className="flex min-w-0 items-start gap-3">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl border border-cyan-200/25 bg-cyan-200/10 text-cyan-100">
              <Icon size={22} aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <div className="text-xs font-semibold uppercase tracking-[0.16em] text-cyan-100/70">
                #{item.rank} Research candidate
              </div>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <h3 className="text-2xl font-black text-white">{item.name}</h3>
                <span className="rounded-full border border-white/[0.14] bg-white/[0.08] px-2.5 py-1 font-mono text-xs font-semibold text-white/[0.72]">
                  {item.ticker || item.symbol}
                </span>
              </div>
            </div>
          </div>
          <span className="shrink-0 rounded-full border border-cyan-200/25 bg-cyan-200/10 px-3 py-1 text-xs font-bold text-cyan-100">
            {formatAssetType(item)}
          </span>
        </div>
      </div>

      <div>
        <div className="mt-5 grid grid-cols-2 gap-3">
          <ScoreTile label="AI Intelligence" value={item.aiScore} />
          <ScoreTile label="Confidence" value={item.confidenceScore} />
        </div>

        <div className="mt-4 flex items-center justify-between gap-3">
          <span className={`rounded-full bg-gradient-to-r px-3 py-1.5 text-xs font-black ${scoreTone(item.aiScore)}`}>
            {label}
          </span>
          <span className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-white/[0.12] bg-white/[0.07] text-white transition group-hover:border-cyan-200/50 group-hover:text-cyan-100">
            <ArrowRight size={17} aria-hidden="true" />
          </span>
        </div>
      </div>
    </Link>
  );
}

export default function HomepageOpportunitiesSection({
  initialOpportunities = topHomepageOpportunities,
  loadLive = true,
}) {
  const scrollRef = useRef(null);
  const [opportunities, setOpportunities] = useState(() => initialOpportunities.slice(0, 3));

  useEffect(() => {
    if (!loadLive) return undefined;
    let active = true;

    fetchHomepageOpportunitySets()
      .then(({ top3 }) => {
        if (active && top3?.length) {
          setOpportunities(top3.slice(0, 3));
        }
      })
      .catch(() => {
        if (active) {
          setOpportunities(initialOpportunities.slice(0, 3));
        }
      });

    return () => {
      active = false;
    };
  }, [initialOpportunities, loadLive]);

  const topThree = useMemo(() => opportunities.slice(0, 3), [opportunities]);

  const scrollCards = (direction) => {
    const node = scrollRef.current;
    if (!node) return;
    node.scrollBy({
      left: direction * Math.min(node.clientWidth * 0.82, 420),
      behavior: 'smooth',
    });
  };

  if (!topThree.length) return null;

  return (
    <section className="w-full max-w-5xl text-left" aria-label="Top opportunities">
      <div className="mb-4 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-cyan-200/80">
            Top Opportunities
          </div>
          <h2 className="mt-2 text-2xl font-black text-white sm:text-3xl">AI-prioritised Top 3</h2>
        </div>

        <Link
          to="/opportunities"
          className="inline-flex h-10 w-fit items-center gap-2 rounded-full bg-white px-4 text-sm font-black text-slate-950 transition hover:bg-cyan-100 md:hidden"
        >
          View All
          <ArrowRight size={16} aria-hidden="true" />
        </Link>

        <div className="hidden items-center gap-2 md:flex">
          <button
            type="button"
            onClick={() => scrollCards(-1)}
            className="inline-flex h-10 w-10 items-center justify-center rounded-full border border-white/[0.12] bg-white/[0.06] text-white transition hover:bg-white/[0.1]"
            aria-label="Scroll opportunities left"
          >
            <ChevronLeft size={18} />
          </button>
          <button
            type="button"
            onClick={() => scrollCards(1)}
            className="inline-flex h-10 w-10 items-center justify-center rounded-full border border-white/[0.12] bg-white/[0.06] text-white transition hover:bg-white/[0.1]"
            aria-label="Scroll opportunities right"
          >
            <ChevronRight size={18} />
          </button>
          <Link
            to="/opportunities"
            className="inline-flex h-10 items-center gap-2 rounded-full bg-white px-4 text-sm font-black text-slate-950 transition hover:bg-cyan-100"
          >
            View All
            <ArrowRight size={16} aria-hidden="true" />
          </Link>
        </div>
      </div>

      <div
        ref={scrollRef}
        className="flex snap-x gap-4 overflow-x-auto pb-3 [scrollbar-width:thin]"
      >
        {topThree.map((item) => (
          <div key={`${item.category}-${item.ticker || item.symbol}`} className="snap-start">
            <OpportunityCard item={item} />
          </div>
        ))}
      </div>
    </section>
  );
}
